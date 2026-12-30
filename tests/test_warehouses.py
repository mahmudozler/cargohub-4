import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from models.warehouses import Warehouses
from database.models import Base, Warehouse

TEST_WAREHOUSES = [
    {"id": 1, "code": "WH001", "name": "Rotterdam", "city": "Rotterdam"},
    {"id": 2, "code": "WH002", "name": "Utrecht", "city": "Utrecht"},
    {"id": 3, "code": "WH003", "name": "Eindhoven", "city": "Eindhoven"},
]

NEW_WAREHOUSE = {"id": 4, "code": "WH004", "name": "Breda", "city": "Breda"}
UPDATED_WAREHOUSE_2 = {"id": 2, "code": "WH002", "name": "Changed", "city": "Utrecht"}


@pytest.fixture
def make_empty_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture
def make_session(make_empty_session):
    with make_empty_session() as db:
        db.add_all(Warehouse(**warehouse) for warehouse in TEST_WAREHOUSES)
        db.commit()
    return make_empty_session


@pytest.fixture
def warehouses(make_session):
    return Warehouses(make_session())


def same(warehouse, expected):
    return all(warehouse[key] == value for key, value in expected.items())


def test_get_warehouses_good(warehouses):
    result = warehouses.get_warehouses()
    assert [warehouse["id"] for warehouse in result] == [1, 2, 3]
    assert all(same(warehouse, expected) for warehouse, expected in zip(result, TEST_WAREHOUSES))


def test_get_warehouses_bad_empty_table(make_empty_session):
    assert Warehouses(make_empty_session()).get_warehouses() == []


def test_get_warehouse_good(warehouses):
    assert same(warehouses.get_warehouse(2), TEST_WAREHOUSES[1])


def test_get_warehouse_bad_unknown_id(warehouses):
    assert warehouses.get_warehouse(99) is None


def test_add_warehouse_good(warehouses, make_session):
    warehouses.add_warehouse(dict(NEW_WAREHOUSE))

    new_warehouse = Warehouses(make_session()).get_warehouse(4)
    assert same(new_warehouse, NEW_WAREHOUSE)
    assert new_warehouse["created_at"].endswith("Z")
    assert new_warehouse["updated_at"] == new_warehouse["created_at"]


def test_add_warehouse_bad_existing_id(warehouses):
    with pytest.raises(IntegrityError):
        warehouses.add_warehouse(dict(NEW_WAREHOUSE, id=1))
    assert len(warehouses.get_warehouses()) == 3


def test_update_warehouse_good(warehouses, make_session):
    warehouses.update_warehouse(2, dict(UPDATED_WAREHOUSE_2))

    reloaded = Warehouses(make_session())
    assert same(reloaded.get_warehouse(2), UPDATED_WAREHOUSE_2)
    assert reloaded.get_warehouse(2)["updated_at"] is not None
    assert same(reloaded.get_warehouse(1), TEST_WAREHOUSES[0])
    assert same(reloaded.get_warehouse(3), TEST_WAREHOUSES[2])


def test_update_warehouse_bad_unknown_id(warehouses):
    assert warehouses.update_warehouse(99, {"id": 99, "name": "Nowhere"}) is None
    assert warehouses.get_warehouse(99) is None
    assert len(warehouses.get_warehouses()) == 3


def test_remove_warehouse_good(warehouses, make_session):
    warehouses.remove_warehouse(2)

    reloaded = Warehouses(make_session())
    assert reloaded.get_warehouse(2) is None
    assert len(reloaded.get_warehouses()) == 2


def test_remove_warehouse_bad_unknown_id(warehouses):
    warehouses.remove_warehouse(99)

def test_remove_warehouse_empty(empty_warehouses):
    empty_warehouses.remove_warehouse(1)

    assert empty_warehouses.data == []
