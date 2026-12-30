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



def reload_warehouses(tmp_path):
    return Warehouses(str(tmp_path) + os.sep)


def test_add_warehouse_good(warehouses, tmp_path):
    warehouses.add_warehouse(dict(NEW_WAREHOUSE))
    warehouses.save()

    new_warehouse = reload_warehouses(tmp_path).get_warehouse(4)
    assert new_warehouse["name"] == "Breda"
    assert "created_at" in new_warehouse and "updated_at" in new_warehouse


def test_add_warehouse_bad_not_saved_without_save(warehouses, tmp_path):
    warehouses.add_warehouse(dict(NEW_WAREHOUSE))

    assert reload_warehouses(tmp_path).get_warehouse(4) is None


def test_update_warehouse_good(warehouses, tmp_path):
    warehouses.update_warehouse(2, dict(UPDATED_WAREHOUSE_2))
    warehouses.save()

    updated = reload_warehouses(tmp_path).get_warehouse(2)
    assert updated["name"] == "Changed"
    assert "updated_at" in updated


def test_update_warehouse_other_warehouses_unchanged(warehouses):
    warehouses.update_warehouse(2, dict(UPDATED_WAREHOUSE_2))

    assert warehouses.data[0] == TEST_WAREHOUSES[0]
    assert warehouses.data[2] == TEST_WAREHOUSES[2]


def test_update_warehouse_bad_unknown_id(warehouses):
    warehouses.update_warehouse(99, {"id": 99, "name": "Nowhere"})

    assert warehouses.data == TEST_WAREHOUSES


def test_remove_warehouse_good(warehouses, tmp_path):
    warehouses.remove_warehouse(2)
    warehouses.save()

    reloaded = reload_warehouses(tmp_path)
    assert reloaded.get_warehouse(2) is None
    assert len(reloaded.data) == 2


def test_remove_warehouse_bad_unknown_id(warehouses):
    warehouses.remove_warehouse(99)

    assert warehouses.data == TEST_WAREHOUSES


def test_remove_warehouse_empty(empty_warehouses):
    empty_warehouses.remove_warehouse(1)

    assert empty_warehouses.data == []
