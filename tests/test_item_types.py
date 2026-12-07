import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from models.item_types import ItemTypes  # pylint: disable=wrong-import-position

# Kleine, vaste testdata: 3 item types.
TEST_ITEM_TYPES = [
    {"id": 1, "name": "Single", "description": "Packaging tier: Single"},
    {"id": 2, "name": "Multipack", "description": "Packaging tier: Multipack"},
    {"id": 3, "name": "Crate", "description": "Packaging tier: Crate"},
]


@pytest.fixture
def item_types(tmp_path):
    """Maak een ItemTypes-model met de 3 test-item-types in een tijdelijke map."""
    (tmp_path / "item_type.json").write_text(json.dumps(TEST_ITEM_TYPES), encoding="utf-8")
    return ItemTypes(str(tmp_path) + os.sep)


# get_item_types

def test_get_item_types_good(item_types):
    """Goed: alle item types komen terug."""
    assert item_types.get_item_types() == TEST_ITEM_TYPES


def test_get_item_types_bad_empty_file(tmp_path):
    """Slecht: een leeg bestand geeft een lege lijst (geen fout)."""
    (tmp_path / "item_type.json").write_text("[]", encoding="utf-8")
    assert ItemTypes(str(tmp_path) + os.sep).get_item_types() == []


# get_item_type

def test_get_item_type_good(item_types):
    """Goed: item type 2 bestaat en komt terug."""
    assert item_types.get_item_type(2) == TEST_ITEM_TYPES[1]


def test_get_item_type_bad_unknown_id(item_types):
    """Slecht: item type 99 bestaat niet, dus None."""
    assert item_types.get_item_type(99) is None


# Hulpfunctie: lees de item types opnieuw uit het bestand, om te zien of save() werkte.

def reload_item_types(tmp_path):
    """Maak een nieuw model dat item_type.json opnieuw inleest."""
    return ItemTypes(str(tmp_path) + os.sep)


NEW_ITEM_TYPE = {"id": 4, "name": "Pallet", "description": "Packaging tier: Pallet"}


# add_item_type (POST)

def test_add_item_type_good(item_types, tmp_path):
    """Goed: na toevoegen en opslaan staat het nieuwe item type in het bestand."""
    item_types.add_item_type(dict(NEW_ITEM_TYPE))
    item_types.save()
    new_item_type = reload_item_types(tmp_path).get_item_type(4)
    assert new_item_type["name"] == "Pallet"
    assert "created_at" in new_item_type and "updated_at" in new_item_type


def test_add_item_type_bad_not_saved_without_save(item_types, tmp_path):
    """Slecht: zonder save() komt het nieuwe item type niet in het bestand."""
    item_types.add_item_type(dict(NEW_ITEM_TYPE))
    assert reload_item_types(tmp_path).get_item_type(4) is None


# update_item_type (PUT)

def test_update_item_type_good(item_types, tmp_path):
    """Goed: na wijzigen en opslaan heeft item type 2 de nieuwe naam."""
    item_types.update_item_type(2, {"id": 2, "name": "Box", "description": "Packaging tier: Box"})
    item_types.save()
    assert reload_item_types(tmp_path).get_item_type(2)["name"] == "Box"


def test_update_item_type_bad_unknown_id(item_types):
    """Slecht: item type 99 bestaat niet, dus er verandert niets."""
    item_types.update_item_type(99, {"id": 99, "name": "X", "description": "Y"})
    assert item_types.get_item_types() == TEST_ITEM_TYPES


# remove_item_type (DELETE)

def test_remove_item_type_good(item_types, tmp_path):
    """Goed: na verwijderen en opslaan is item type 2 weg."""
    item_types.remove_item_type(2)
    item_types.save()
    reloaded = reload_item_types(tmp_path)
    assert reloaded.get_item_type(2) is None
    assert len(reloaded.get_item_types()) == 2


def test_remove_item_type_bad_unknown_id(item_types):
    """Slecht: item type 99 bestaat niet, dus er verandert niets."""
    item_types.remove_item_type(99)
    assert item_types.get_item_types() == TEST_ITEM_TYPES


# get_missing_fields (controle bij POST en PUT)

def test_get_missing_fields_good(item_types):
    """Goed: een compleet item type mist geen velden."""
    assert item_types.get_missing_fields(dict(NEW_ITEM_TYPE)) == []


def test_get_missing_fields_bad_missing_fields(item_types):
    """Slecht: een item type zonder name en description mist precies die twee velden."""
    assert item_types.get_missing_fields({"id": 4}) == ["name", "description"]
