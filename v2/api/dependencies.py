from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from providers import auth_provider

# Swagger authorize knop waar je de API key invult.
api_key_header = APIKeyHeader(name="API_KEY", auto_error=False)


def require_access(resource):
    """Controle die kijkt of de API key bestaat en deze resource mag gebruiken."""
    def check(request: Request, api_key: str | None = Security(api_key_header)):
        user = auth_provider.get_user(api_key)
        if user is None:
            raise HTTPException(status_code=401, detail="Geen geldige API key")
        method = request.method.lower()  
        if not auth_provider.has_access(user, [resource], method):
            raise HTTPException(status_code=403, detail="Geen rechten voor deze actie")
        return user

    return check
