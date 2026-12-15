import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from providers import data_provider  # pylint: disable=wrong-import-position,unused-import
from models.shipment_items import ShipmentItems  # pylint: disable=wrong-import-position

TEST_SHIPMENT_ITEMS = [
    {"id": 1, "shipment_id": 1, "item_id": 10, "amount": 5},
    {"id": 2, "shipment_id": 1, "item_id": 11, "amount": 2},
    {"id": 3, "shipment_id": 2, "item_id": 10, "amount": 7},
]


@pytest.fixture
def shipment_items(tmp_path):
    (tmp_path / "shipment_item.json").write_text(
        json.dumps(TEST_SHIPMENT_ITEMS), encoding="utf-8"
    )
    return ShipmentItems(str(tmp_path) + os.sep)


def test_get_items_for_shipment_good(shipment_items):
    items = shipment_items.get_items_for_shipment(1)

    assert [item["id"] for item in items] == [1, 2]


def test_get_items_for_shipment_other_shipment(shipment_items):
    items = shipment_items.get_items_for_shipment(2)

    assert items == [TEST_SHIPMENT_ITEMS[2]]


def test_get_items_for_shipment_bad_unknown_id(shipment_items):
    assert shipment_items.get_items_for_shipment(99) == []


def test_set_items_for_shipment_good(shipment_items):
    shipment_items.set_items_for_shipment(1, [{"item_id": 12, "amount": 4}])

    items = shipment_items.get_items_for_shipment(1)
    assert len(items) == 1
    assert items[0]["item_id"] == 12
    assert items[0]["amount"] == 4
    assert items[0]["shipment_id"] == 1


def test_set_items_for_shipment_keeps_other_shipments(shipment_items):
    shipment_items.set_items_for_shipment(1, [{"item_id": 12, "amount": 4}])

    assert shipment_items.get_items_for_shipment(2) == [TEST_SHIPMENT_ITEMS[2]]


def test_set_items_for_shipment_new_ids_are_unique(shipment_items):
    shipment_items.set_items_for_shipment(
        1, [{"item_id": 12, "amount": 4}, {"item_id": 13, "amount": 1}]
    )

    ids = [item["id"] for item in shipment_items.data]
    assert len(ids) == len(set(ids))
    assert [item["id"] for item in shipment_items.get_items_for_shipment(1)] == [4, 5]


def test_set_items_for_shipment_empty_list(shipment_items):
    shipment_items.set_items_for_shipment(1, [])

    assert shipment_items.get_items_for_shipment(1) == []
    assert len(shipment_items.data) == 1


def test_remove_items_for_shipment_good(shipment_items):
    shipment_items.remove_items_for_shipment(1)

    assert shipment_items.get_items_for_shipment(1) == []
    assert shipment_items.data == [TEST_SHIPMENT_ITEMS[2]]


def test_remove_items_for_shipment_bad_unknown_id(shipment_items):
    shipment_items.remove_items_for_shipment(99)

    assert shipment_items.data == TEST_SHIPMENT_ITEMS


def test_set_items_for_shipment_saved(shipment_items, tmp_path):
    shipment_items.set_items_for_shipment(2, [{"item_id": 12, "amount": 4}])
    shipment_items.save()

    reloaded = ShipmentItems(str(tmp_path) + os.sep)
    items = reloaded.get_items_for_shipment(2)
    assert [(item["item_id"], item["amount"]) for item in items] == [(12, 4)]


def test_remove_items_for_shipment_saved(shipment_items, tmp_path):
    shipment_items.remove_items_for_shipment(1)
    shipment_items.save()

    reloaded = ShipmentItems(str(tmp_path) + os.sep)
    assert reloaded.data == [TEST_SHIPMENT_ITEMS[2]]


def test_set_items_for_shipment_bad_not_saved_without_save(shipment_items, tmp_path):
    shipment_items.set_items_for_shipment(1, [])

    reloaded = ShipmentItems(str(tmp_path) + os.sep)
    assert reloaded.data == TEST_SHIPMENT_ITEMS
