from fastapi import APIRouter, Body, Depends, HTTPException

from dependencies import require_access
from providers import data_provider

router = APIRouter(
    prefix="/item_lines",
    tags=["item_lines"],
    dependencies=[Depends(require_access("item_lines"))],
)

ITEM_LINE_EXAMPLE = {
    "id": 15,
    "name": "Demo",
    "description": "Jumbo assortment line: Demo",
}


def find_item_line(item_lines, item_line_id):
    """Geeft de item line met id, of stuur 404."""
    item_line = item_lines.get_item_line(item_line_id)
    if item_line is None:
        raise HTTPException(status_code=404, detail=f"item line {item_line_id} bestaat niet")
    return item_line


def check_fields(item_lines, item_line):
    """Stuurt 422 als er verplichte velden ontbreken."""
    missing = item_lines.get_missing_fields(item_line)
    if missing:
        raise HTTPException(status_code=422, detail=f"Deze velden ontbreken: {', '.join(missing)}")


@router.get("", summary="Alle item lines")
def get_item_lines():
    return data_provider.fetch_item_line_pool().get_item_lines()


@router.get("/{item_line_id}", summary="Eén item line")
def get_item_line(item_line_id: int):
    return find_item_line(data_provider.fetch_item_line_pool(), item_line_id)


@router.get("/{item_line_id}/items", summary="Items van deze item line")
def get_item_line_items(item_line_id: int):
    item_line = find_item_line(data_provider.fetch_item_line_pool(), item_line_id)
    return data_provider.fetch_item_pool().get_items_for_item_line(item_line["id"])


@router.post("", status_code=201, summary="Item line toevoegen")
def add_item_line(item_line: dict = Body(..., examples=[ITEM_LINE_EXAMPLE])):
    item_lines = data_provider.fetch_item_line_pool()
    check_fields(item_lines, item_line)
    item_lines.add_item_line(item_line)
    item_lines.save()
    return item_line


@router.put("/{item_line_id}", summary="Item line vervangen")
def update_item_line(item_line_id: int, item_line: dict = Body(..., examples=[ITEM_LINE_EXAMPLE])):
    item_lines = data_provider.fetch_item_line_pool()
    find_item_line(item_lines, item_line_id)
    check_fields(item_lines, item_line)
    item_lines.update_item_line(item_line_id, item_line)
    item_lines.save()
    return item_line


@router.delete("/{item_line_id}", summary="Item line verwijderen")
def delete_item_line(item_line_id: int):
    item_lines = data_provider.fetch_item_line_pool()
    find_item_line(item_lines, item_line_id)
    item_lines.remove_item_line(item_line_id)
    item_lines.save()
    return {"message": f"item line {item_line_id} verwijderd"}
