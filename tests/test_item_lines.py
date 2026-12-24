import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Zodat "from models.item_lines import ItemLines" werkt, net als in v2/api/main.py.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

# pylint: disable=wrong-import-position,wrong-import-order
from database.models import Base, ItemLine
from models.item_lines import ItemLines

# Kleine, vaste testdata: 3 item lines.
TEST_ITEM_LINES = [
    {"id": 1, "name": "Zuivel", "description": "Melk, kaas en yoghurt"},
    {"id": 2, "name": "Diepvries", "description": "Diepvriesproducten"},
    {"id": 3, "name": "Brood", "description": "Brood en banket"},
]


@pytest.fixture
def make_session():
    """Een testdatabase in het geheugen met test item lines erin."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        db.add_all(ItemLine(**item_line) for item_line in TEST_ITEM_LINES)
        db.commit()
    return session_factory


@pytest.fixture
def item_lines(make_session):
    """Een ItemLines model dat met de test database."""
    return ItemLines(make_session())


def same(item_line, expected):
    """True als alle velden uit expected dezelfde waarde hebben in item_line."""
    return all(item_line[key] == value for key, value in expected.items())


# get_item_lines

def test_get_item_lines_good(item_lines):
    """Goed: alle item lines komen terug."""
    result = item_lines.get_item_lines()
    assert [item_line["id"] for item_line in result] == [1, 2, 3]
    assert all(same(item_line, expected) for item_line, expected in zip(result, TEST_ITEM_LINES))


def test_get_item_lines_bad_empty_table():
    """Slecht: een lege tabel geeft een lege lijst."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    assert ItemLines(sessionmaker(bind=engine)()).get_item_lines() == []


# get_item_line

def test_get_item_line_good(item_lines):
    """Goed: item line 2 bestaat en komt terug."""
    assert same(item_lines.get_item_line(2), TEST_ITEM_LINES[1])


def test_get_item_line_bad_unknown_id(item_lines):
    """Slecht: item line 99 bestaat niet, dus None."""
    assert item_lines.get_item_line(99) is None


# Testdata voor POST en PUT.
NEW_ITEM_LINE = {"id": 4, "name": "Groente", "description": "Groente en fruit"}
UPDATED_ITEM_LINE_2 = {"id": 2, "name": "Vriezer", "description": "Alles uit de vriezer"}


# add_item_line (POST)

def test_add_item_line_good(item_lines, make_session):
    """Goed: de nieuwe item line staat in de database met tijden erbij."""
    item_lines.add_item_line(dict(NEW_ITEM_LINE))

    new_item_line = ItemLines(make_session()).get_item_line(4)
    assert same(new_item_line, NEW_ITEM_LINE)
    assert new_item_line["created_at"] is not None and new_item_line["updated_at"] is not None


def test_add_item_line_bad_existing_id(item_lines):
    """Slecht: id 1 bestaat al, dus de database weigert het en er komt niets bij."""
    with pytest.raises(Exception):
        item_lines.add_item_line(dict(NEW_ITEM_LINE, id=1))
    assert len(item_lines.get_item_lines()) == 3


# update_item_line (PUT)

def test_update_item_line_good(item_lines, make_session):
    """Goed: item line 2 krijgt de nieuwe gegevens ook bij opnieuw ophalen."""
    item_lines.update_item_line(2, dict(UPDATED_ITEM_LINE_2))

    reloaded = ItemLines(make_session()).get_item_line(2)
    assert same(reloaded, UPDATED_ITEM_LINE_2)
    assert reloaded["updated_at"] is not None


def test_update_item_line_bad_unknown_id(item_lines):
    """Slecht: item line 99 bestaat niet, dus None en er verandert niets."""
    assert item_lines.update_item_line(99, {"id": 99, "name": "X"}) is None
    assert item_lines.get_item_line(99) is None
    assert len(item_lines.get_item_lines()) == 3


# remove_item_line (DELETE)

def test_remove_item_line_good(item_lines, make_session):
    """Goed: item line 2 is weg ook bij opnieuw ophalen."""
    item_lines.remove_item_line(2)

    reloaded = ItemLines(make_session())
    assert reloaded.get_item_line(2) is None
    assert len(reloaded.get_item_lines()) == 2


def test_remove_item_line_bad_unknown_id(item_lines):
    """Slecht: item line 99 bestaat niet, dus de tabel blijft hetzelfde."""
    item_lines.remove_item_line(99)
    assert len(item_lines.get_item_lines()) == 3


# get_missing_fields (controle bij POST en PUT)

def test_get_missing_fields_good(item_lines):
    """Goed: een complete item line mist geen velden."""
    assert item_lines.get_missing_fields(dict(NEW_ITEM_LINE)) == []


def test_get_missing_fields_bad_missing_fields(item_lines):
    """Slecht: een item line zonder name en description mist precies die twee velden."""
    assert item_lines.get_missing_fields({"id": 5}) == ["name", "description"]
