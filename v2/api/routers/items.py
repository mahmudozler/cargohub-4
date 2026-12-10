from fastapi import APIRouter, Body, Depends, HTTPException

from dependencies import require_access
from providers import data_provider

router = APIRouter(
    prefix="/items",
    tags=["items"],
    dependencies=[Depends(require_access("items"))],
)

ITEM_EXAMPLE = {
    "id": 11721,
    "code": "DEMO123",
    "description": "Demo item",
    "item_line_id": 1,
    "item_group_id": 1,
    "item_type_id": 1,
    "supplier_id": 1,
}


def find_item(items, item_id):
    """Geeft het item met id, of stuur 404."""
    item = items.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"item {item_id} bestaat niet")
    return item


def check_fields(items, item):
    """Stuurt 422 als er verplichte velden ontbreken."""
    missing = items.get_missing_fields(item)
    if missing:
        raise HTTPException(status_code=422, detail=f"Deze velden ontbreken: {', '.join(missing)}")


@router.get("", summary="Alle items")
def get_items():
    return data_provider.fetch_item_pool().get_items()


@router.get("/{item_id}", summary="Eén item")
def get_item(item_id: int):
    return find_item(data_provider.fetch_item_pool(), item_id)


@router.get("/{item_id}/inventory", summary="Voorraad van een item")
def get_item_inventory(item_id: int):
    item = find_item(data_provider.fetch_item_pool(), item_id)
    return data_provider.fetch_inventory_pool().get_inventories_for_item(item["id"])


@router.get("/{item_id}/inventory/totals", summary="Totale voorraad van een item")
def get_item_inventory_totals(item_id: int):
    item = find_item(data_provider.fetch_item_pool(), item_id)
    return data_provider.fetch_inventory_pool().get_inventory_totals_for_item(item["id"])


@router.post("", status_code=201, summary="Item toevoegen")
def add_item(item: dict = Body(..., examples=[ITEM_EXAMPLE])):
    items = data_provider.fetch_item_pool()
    check_fields(items, item)
    items.add_item(item)
    items.save()
    return item


@router.put("/{item_id}", summary="Item vervangen")
def update_item(item_id: int, item: dict = Body(..., examples=[ITEM_EXAMPLE])):
    items = data_provider.fetch_item_pool()
    find_item(items, item_id)
    check_fields(items, item)
    items.update_item(item_id, item)
    items.save()
    return item


@router.delete("/{item_id}", summary="Item verwijderen")
def delete_item(item_id: int):
    items = data_provider.fetch_item_pool()
    find_item(items, item_id)
    items.remove_item(item_id)
    items.save()
    return {"message": f"item {item_id} verwijderd"}
