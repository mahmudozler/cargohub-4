import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from processors import notification_processor
from routers import items, item_types, item_lines

# Max grootte van een requestbody in bytes. Daarboven > 413.
MAX_BODY_SIZE = 1_000_000

# Rate limiting: max verzoeken per 60 seconden per IPadres. Daarboven > 429.
RATE_LIMIT_REQUESTS = 100
RATE_LIMIT_WINDOW_SEC = 60
_request_times = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app):
    notification_processor.start()
    yield


app = FastAPI(title="CargoHub API", version="2.0", lifespan=lifespan)

# Elke resource is een router.
app.include_router(items.router, prefix="/api/v2")
app.include_router(item_types.router, prefix="/api/v2")
app.include_router(item_lines.router, prefix="/api/v2")


# Middleware: gebeurt bij elk verzoek, voor de route

@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Stuurt 429 als dit IPadres te veel verzoeken doet."""
    now = time.monotonic()
    times = _request_times[request.client.host if request.client else "onbekend"]
    while times and now - times[0] > RATE_LIMIT_WINDOW_SEC:
        times.popleft()
    if len(times) >= RATE_LIMIT_REQUESTS:
        retry_after = int(RATE_LIMIT_WINDOW_SEC - (now - times[0])) + 1
        return JSONResponse(
            status_code=429,
            content={"error": f"Te veel verzoeken, probeer het over {retry_after} seconden opnieuw"},
            headers={"Retry-After": str(retry_after)},
        )
    times.append(now)
    return await call_next(request)


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    """Stuurt 413 als de body groter is dan MAX_BODY_SIZE."""
    length_text = request.headers.get("content-length")
    if length_text is not None:
        if not length_text.isdigit():
            return JSONResponse(status_code=400, content={"error": "Ongeldige Content-Length"})
        if int(length_text) > MAX_BODY_SIZE:
            return JSONResponse(
                status_code=413,
                content={"error": f"De body mag maximaal {MAX_BODY_SIZE} bytes zijn"},
            )
    return await call_next(request)


# Foutmeldingen: altijd {error: ...} net als in de oude main.py

@app.exception_handler(StarletteHTTPException)
async def http_error(_request, exc):
    """404, 401, 403, ..."""
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail},
                        headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_error(_request, exc):
    """422: verkeerd id of geen geldige json body."""
    first = exc.errors()[0]
    if first.get("type") == "json_invalid" or first.get("loc", [""])[0] == "body":
        message = "De body moet geldige JSON zijn"
    else:
        field = first.get("loc", ["", "?"])[-1]
        message = f"{field} heeft een ongeldige waarde"
    return JSONResponse(status_code=422, content={"error": message})


@app.exception_handler(Exception)
async def server_error(_request, _exc):
    """Alle andere fouten: 500."""
    return JSONResponse(status_code=500, content={"error": "Er ging iets mis op de server"})
