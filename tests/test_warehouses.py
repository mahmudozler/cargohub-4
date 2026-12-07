import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from models.warehouses import Warehouses


TEST_WAREHOUSES = [
    {"id": 1, "code": "WH001", "name": "Rotterdam", "city": "Rotterdam"},
    {"id": 2, "code": "WH002", "name": "Utrecht", "city": "Utrecht"},
    {"id": 3, "code": "WH003", "name": "Eindhoven", "city": "Eindhoven"},
]


@pytest.fixture
def warehouses(tmp_path):
    (tmp_path / "warehouse.json").write_text(json.dumps(TEST_WAREHOUSES), encoding="utf-8")
    return Warehouses(str(tmp_path) + os.sep)


@pytest.fixture
def empty_warehouses(tmp_path):
    (tmp_path / "warehouse.json").write_text("[]", encoding="utf-8")
    return Warehouses(str(tmp_path) + os.sep)


def test_get_warehouses_good(warehouses):
    assert warehouses.get_warehouses() == TEST_WAREHOUSES


def test_get_warehouses_empty(empty_warehouses):
    assert empty_warehouses.get_warehouses() == []


def test_get_warehouse_good(warehouses):
    assert warehouses.get_warehouse(2) == TEST_WAREHOUSES[1]


def test_get_warehouse_bad_unknown_id(warehouses):
    assert warehouses.get_warehouse(999) is None


def test_get_warehouse_empty(empty_warehouses):
    assert empty_warehouses.get_warehouse(1) is None


def test_get_warehouses_does_not_change_stored_data(warehouses):
    warehouses.get_warehouses()
    warehouses.get_warehouse(1)

    assert warehouses.data == TEST_WAREHOUSES


NEW_WAREHOUSE = {"id": 4, "code": "WH004", "name": "Breda", "city": "Breda"}
UPDATED_WAREHOUSE_2 = {"id": 2, "code": "WH002", "name": "Changed", "city": "Utrecht"}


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
