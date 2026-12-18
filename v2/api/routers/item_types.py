from fastapi import APIRouter, Body, Depends, HTTPException

from dependencies import require_access
from providers import data_provider

router = APIRouter(
    prefix="/item_types",
    tags=["item_types"],
    dependencies=[Depends(require_access("item_types"))],
)

ITEM_TYPE_EXAMPLE = {
    "id": 4,
    "name": "Demo",
    "description": "Packaging tier: Demo",
}


def find_item_type(item_types, item_type_id):
    """Geeft het item type met id, of stuur 404."""
    item_type = item_types.get_item_type(item_type_id)
    if item_type is None:
        raise HTTPException(status_code=404, detail=f"item type {item_type_id} bestaat niet")
    return item_type


def check_fields(item_types, item_type):
    """Stuurt 422 als er verplichte velden ontbreken."""
    missing = item_types.get_missing_fields(item_type)
    if missing:
        raise HTTPException(status_code=422, detail=f"Deze velden ontbreken: {', '.join(missing)}")


@router.get("", summary="Alle item types")
def get_item_types():
    return data_provider.fetch_item_type_pool().get_item_types()


@router.get("/{item_type_id}", summary="Eén item type")
def get_item_type(item_type_id: int):
    return find_item_type(data_provider.fetch_item_type_pool(), item_type_id)


@router.get("/{item_type_id}/items", summary="Items van dit item type")
def get_item_type_items(item_type_id: int):
    item_type = find_item_type(data_provider.fetch_item_type_pool(), item_type_id)
    return data_provider.fetch_item_pool().get_items_for_item_type(item_type["id"])


@router.post("", status_code=201, summary="Item type toevoegen")
def add_item_type(item_type: dict = Body(..., examples=[ITEM_TYPE_EXAMPLE])):
    item_types = data_provider.fetch_item_type_pool()
    check_fields(item_types, item_type)
    item_types.add_item_type(item_type)
    item_types.save()
    return item_type


@router.put("/{item_type_id}", summary="Item type vervangen")
def update_item_type(item_type_id: int, item_type: dict = Body(..., examples=[ITEM_TYPE_EXAMPLE])):
    item_types = data_provider.fetch_item_type_pool()
    find_item_type(item_types, item_type_id)
    check_fields(item_types, item_type)
    item_types.update_item_type(item_type_id, item_type)
    item_types.save()
    return item_type


@router.delete("/{item_type_id}", summary="Item type verwijderen")
def delete_item_type(item_type_id: int):
    item_types = data_provider.fetch_item_type_pool()
    find_item_type(item_types, item_type_id)
    item_types.remove_item_type(item_type_id)
    item_types.save()
    return {"message": f"item type {item_type_id} verwijderd"}
