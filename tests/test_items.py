import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Zodat "from models.items import Items" werkt, net als in v2/api/main.py.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from database.models import Base, Item # pylint: disable=wrong-import-position,wrong-import-order
from models.items import Items

# Kleine, vaste testdata: 3 items.
TEST_ITEMS = [
    {"id": 1, "item_line_id": 1, "item_group_id": 1, "item_type_id": 1, "supplier_id": 10},
    {"id": 2, "item_line_id": 2, "item_group_id": 1, "item_type_id": 2, "supplier_id": 10},
    {"id": 3, "item_line_id": 1, "item_group_id": 2, "item_type_id": 1, "supplier_id": 11},
]


@pytest.fixture
def make_session():
    """Een lege testdatabase in het geheugen met testitems erin."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        db.add_all(Item(**item) for item in TEST_ITEMS)
        db.commit()
    return session_factory


@pytest.fixture
def items(make_session):
    """Een Items model dat met de testdatabase werkt."""
    return Items(make_session())


def same(item, expected):
    """True als alle velden uit expected dezelfde waarde hebben in item."""
    return all(item[key] == value for key, value in expected.items())


# get_items

def test_get_items_good(items):
    """Goed: alle items komen terug, gesorteerd op id."""
    result = items.get_items()
    assert [item["id"] for item in result] == [1, 2, 3]
    assert all(same(item, expected) for item, expected in zip(result, TEST_ITEMS))


def test_get_items_bad_empty_table():
    """Slecht: een lege tabel geeft een lege lijst."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    assert Items(sessionmaker(bind=engine)()).get_items() == []


# get_item

def test_get_item_good(items):
    """Goed: item 2 bestaat en komt terug."""
    assert same(items.get_item(2), TEST_ITEMS[1])


def test_get_item_bad_unknown_id(items):
    """Slecht: item 99 bestaat niet, dus None."""
    assert items.get_item(99) is None


# get_items_for_item_line

def test_get_items_for_item_line_good(items):
    """Goed: item line 1 bevat de items 1 en 3 (alleen de id's)."""
    assert items.get_items_for_item_line(1) == [1, 3]


def test_get_items_for_item_line_bad_unknown_id(items):
    """Slecht: item line 99 bestaat niet, dus een lege lijst."""
    assert items.get_items_for_item_line(99) == []


# get_items_for_item_group

def test_get_items_for_item_group_good(items):
    """Goed: item group 1 bevat de items 1 en 2 (alleen de id's)."""
    assert items.get_items_for_item_group(1) == [1, 2]


def test_get_items_for_item_group_bad_unknown_id(items):
    """Slecht: item group 99 bestaat niet, dus een lege lijst."""
    assert items.get_items_for_item_group(99) == []


# get_items_for_item_type

def test_get_items_for_item_type_good(items):
    """Goed: item type 2 bevat alleen item 2 (alleen het id)."""
    assert items.get_items_for_item_type(2) == [2]


def test_get_items_for_item_type_bad_unknown_id(items):
    """Slecht: item type 99 bestaat niet, dus een lege lijst."""
    assert items.get_items_for_item_type(99) == []


# get_items_for_supplier

def test_get_items_for_supplier_good(items):
    """Goed: leverancier 11 heeft item 3 (het hele item, niet alleen het id)."""
    result = items.get_items_for_supplier(11)
    assert len(result) == 1 and same(result[0], TEST_ITEMS[2])


def test_get_items_for_supplier_bad_unknown_id(items):
    """Slecht: leverancier 99 bestaat niet, dus een lege lijst."""
    assert items.get_items_for_supplier(99) == []


# Testdata voor POST en PUT.
NEW_ITEM = {"id": 4, "item_line_id": 3, "item_group_id": 3, "item_type_id": 3, "supplier_id": 12}
UPDATED_ITEM_2 = {"id": 2, "item_line_id": 9, "item_group_id": 1, "item_type_id": 2,
                  "supplier_id": 10}


# add_item (POST)

def test_add_item_good(items, make_session):
    """Goed: het nieuwe item staat in de database, met tijden erbij."""
    items.add_item(dict(NEW_ITEM))

    new_item = Items(make_session()).get_item(4)
    assert same(new_item, NEW_ITEM)
    assert new_item["created_at"] is not None and new_item["updated_at"] is not None


def test_add_item_bad_existing_id(items):
    """Slecht: id 1 bestaat al, dus de database weigert het en er komt niets bij."""
    with pytest.raises(Exception):
        items.add_item(dict(NEW_ITEM, id=1))
    assert len(items.get_items()) == 3


# update_item (PUT)

def test_update_item_good(items, make_session):
    """Goed: item 2 krijgt de nieuwe gegevens, ook bij opnieuw ophalen."""
    items.update_item(2, dict(UPDATED_ITEM_2))

    reloaded = Items(make_session()).get_item(2)
    assert reloaded["item_line_id"] == 9
    assert reloaded["updated_at"] is not None


def test_update_item_bad_unknown_id(items):
    """Slecht: item 99 bestaat niet, dus None en er verandert niets."""
    assert items.update_item(99, {"id": 99, "item_line_id": 9}) is None
    assert items.get_item(99) is None
    assert len(items.get_items()) == 3


# remove_item (DELETE)

def test_remove_item_good(items, make_session):
    """Goed: item 2 is weg, ook bij opnieuw ophalen."""
    items.remove_item(2)

    reloaded = Items(make_session())
    assert reloaded.get_item(2) is None
    assert len(reloaded.get_items()) == 2


def test_remove_item_bad_unknown_id(items):
    """Slecht: item 99 bestaat niet, dus de tabel blijft hetzelfde."""
    items.remove_item(99)
    assert len(items.get_items()) == 3


# get_missing_fields (controle bij POST en PUT)

def test_get_missing_fields_good(items):
    """Goed: een compleet item mist geen velden."""
    complete = {"id": 5, "code": "ITM-5", "description": "Test", "item_line_id": 1,
                "item_group_id": 1, "item_type_id": 1, "supplier_id": 1}
    assert items.get_missing_fields(complete) == []


def test_get_missing_fields_bad_missing_fields(items):
    """Slecht: een item zonder code en description mist precies die twee velden."""
    incomplete = {"id": 5, "item_line_id": 1, "item_group_id": 1, "item_type_id": 1,
                  "supplier_id": 1}
    assert items.get_missing_fields(incomplete) == ["code", "description"]
