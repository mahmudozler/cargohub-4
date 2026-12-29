import json
import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from providers import data_provider
from models.transfers import Transfers
from database.models import Base, Transfer, TransferItem

TEST_TRANSFERS = [
    {"id": 1, "reference": "TR00001", "from_location_id": 100, "to_location_id": 200, "transfer_status": "Scheduled"},
    {"id": 2, "reference": "TR00002", "from_location_id": 200, "to_location_id": 100, "transfer_status": "Processed"},
    {"id": 3, "reference": "TR00003", "from_location_id": 300, "to_location_id": 100, "transfer_status": "Scheduled"},
]

TEST_TRANSFER_ITEMS = [
    {"id": 1, "transfer_id": 1, "item_id": 10, "amount": 5},
    {"id": 2, "transfer_id": 1, "item_id": 11, "amount": 2},
    {"id": 3, "transfer_id": 2, "item_id": 12, "amount": 7},
]

EXPECTED_TRANSFERS = [
    {**TEST_TRANSFERS[0], "items": [{"item_id": 10, "amount": 5}, {"item_id": 11, "amount": 2}]},
    {**TEST_TRANSFERS[1], "items": [{"item_id": 12, "amount": 7}]},
    {**TEST_TRANSFERS[2], "items": []},
]

TEST_INVENTORY = [
    {"item_id": 10, "location_id": 100, "quantity_on_hand": 50},
    {"item_id": 10, "location_id": 200, "quantity_on_hand": 1},
    {"item_id": 11, "location_id": 100, "quantity_on_hand": 20},
]

NEW_TRANSFER = {"id": 4, "reference": "TR00004", "from_location_id": 100, "to_location_id": 200}
UPDATED_TRANSFER_2 = {"id": 2, "reference": "CHANGED", "transfer_status": "Scheduled"}


@pytest.fixture
def empty_transfers(transfers, tmp_path):
    (tmp_path / "transfer.json").write_text("[]", encoding="utf-8")
    return Transfers(str(tmp_path) + os.sep)


def test_get_transfers_good(transfers):
    assert transfers.get_transfers() == EXPECTED_TRANSFERS


def test_get_transfers_empty(empty_transfers):
    assert empty_transfers.get_transfers() == []


def test_get_transfer_good(transfers):
    assert transfers.get_transfer(2) == EXPECTED_TRANSFERS[1]


def test_get_transfer_bad_unknown_id(transfers):
    assert transfers.get_transfer(999) is None


def test_get_transfer_empty(empty_transfers):
    assert empty_transfers.get_transfer(1) is None


def test_get_transfer_without_items(transfers):
    assert transfers.get_transfer(3) == EXPECTED_TRANSFERS[2]


def test_get_items_in_transfer_good(transfers):
    assert transfers.get_items_in_transfer(1) == [
        {"item_id": 10, "amount": 5},
        {"item_id": 11, "amount": 2},
    ]


def test_get_items_in_transfer_bad_unknown_id(transfers):
    assert transfers.get_items_in_transfer(999) == []


def test_get_items_in_transfer_without_items(transfers):
    assert transfers.get_items_in_transfer(3) == []


def test_get_transfers_does_not_change_stored_data(transfers):
    transfers.get_transfers()
    transfers.get_transfer(1)

    assert transfers.data == TEST_TRANSFERS

TEST_INVENTORIES = [
    {"item_id": 10, "location_id": 100, "quantity_on_hand": 50},
    {"item_id": 10, "location_id": 200, "quantity_on_hand": 1},
    {"item_id": 11, "location_id": 100, "quantity_on_hand": 20},
]

NEW_TRANSFER = {"id": 4, "reference": "TR00004", "from_location_id": 100, "to_location_id": 200}
UPDATED_TRANSFER_2 = {"id": 2, "reference": "CHANGED", "transfer_status": "Processed"}
COMMIT_TRANSFER = {**NEW_TRANSFER, "items": [{"item_id": 10, "amount": 5}, {"item_id": 11, "amount": 2}]}


def reload_transfers(tmp_path):
    return Transfers(str(tmp_path) + os.sep)


def read_json(tmp_path, name):
    return json.loads((tmp_path / name).read_text(encoding="utf-8"))


def read_stock(tmp_path):
    return {
        (row["item_id"], row["location_id"]): row["quantity_on_hand"]
        for row in read_json(tmp_path, "inventory.json")
    }


@pytest.fixture
def inventory(tmp_path):
    (tmp_path / "inventory.json").write_text(json.dumps(TEST_INVENTORIES), encoding="utf-8")


def test_add_transfer_good(transfers, tmp_path):
    transfers.add_transfer({**NEW_TRANSFER, "items": [{"item_id": 10, "amount": 3}]})
    transfers.save()

    new_transfer = reload_transfers(tmp_path).get_transfer(4)
    assert new_transfer["transfer_status"] == "Scheduled"
    assert new_transfer["items"] == [{"item_id": 10, "amount": 3}]
    assert "created_at" in new_transfer and "updated_at" in new_transfer


def test_add_transfer_items_not_in_transfer_record(transfers):
    transfers.add_transfer({**NEW_TRANSFER, "items": [{"item_id": 10, "amount": 3}]})

    assert "items" not in transfers.data[-1]


def test_add_transfer_without_items(transfers, tmp_path):
    transfers.add_transfer(dict(NEW_TRANSFER))
    transfers.save()

    assert reload_transfers(tmp_path).get_transfer(4)["items"] == []


def test_add_transfer_bad_not_saved_without_save(transfers, tmp_path):
    transfers.add_transfer(dict(NEW_TRANSFER))

    assert reload_transfers(tmp_path).get_transfer(4) is None


def test_update_transfer_good(transfers, tmp_path):
    transfers.update_transfer(2, {**UPDATED_TRANSFER_2, "items": [{"item_id": 20, "amount": 1}]})
    transfers.save()

    updated = reload_transfers(tmp_path).get_transfer(2)
    assert updated["reference"] == "CHANGED"
    assert updated["items"] == [{"item_id": 20, "amount": 1}]
    assert "updated_at" in updated


def test_update_transfer_keeps_items_without_items_in_body(transfers, tmp_path):
    transfers.update_transfer(2, dict(UPDATED_TRANSFER_2))
    transfers.save()

    assert reload_transfers(tmp_path).get_items_in_transfer(2) == [{"item_id": 12, "amount": 7}]


def test_update_transfer_other_transfers_unchanged(transfers):
    transfers.update_transfer(2, dict(UPDATED_TRANSFER_2))

    assert transfers.data[0] == TEST_TRANSFERS[0]
    assert transfers.data[2] == TEST_TRANSFERS[2]


def test_update_transfer_bad_unknown_id(transfers, tmp_path):
    transfers.update_transfer(99, {"id": 99, "items": [{"item_id": 10, "amount": 1}]})

    assert transfers.data == TEST_TRANSFERS
    assert read_json(tmp_path, "transfer_item.json") == TEST_TRANSFER_ITEMS


def test_commit_transfer_good(transfers, inventory, tmp_path):
    transfers.add_transfer(json.loads(json.dumps(COMMIT_TRANSFER)))

    assert transfers.commit_transfer(4) is True
    transfers.save()

    committed = reload_transfers(tmp_path).get_transfer(4)
    assert committed["transfer_status"] == "Processed"
    assert committed["items"] == COMMIT_TRANSFER["items"]
    stock = read_stock(tmp_path)
    assert stock[(10, 100)] == 45
    assert stock[(10, 200)] == 6
    assert stock[(11, 100)] == 18


def test_commit_transfer_creates_inventory_at_destination(transfers, inventory, tmp_path):
    transfers.add_transfer(json.loads(json.dumps(COMMIT_TRANSFER)))
    transfers.commit_transfer(4)

    assert read_stock(tmp_path)[(11, 200)] == 2


def test_commit_transfer_bad_unknown_id(transfers, inventory, tmp_path):
    assert transfers.commit_transfer(99) is False

    assert transfers.data == TEST_TRANSFERS
    assert read_json(tmp_path, "inventory.json") == TEST_INVENTORIES


def test_remove_transfer_good(transfers, tmp_path):
    transfers.remove_transfer(1)
    transfers.save()

    reloaded = reload_transfers(tmp_path)
    assert reloaded.get_transfer(1) is None
    assert len(reloaded.data) == 2
    assert reloaded.get_items_in_transfer(1) == []
    assert reloaded.get_items_in_transfer(2) == [{"item_id": 12, "amount": 7}]


def test_remove_transfer_bad_unknown_id(transfers, tmp_path):
    transfers.remove_transfer(99)

    assert transfers.data == TEST_TRANSFERS
    assert read_json(tmp_path, "transfer_item.json") == TEST_TRANSFER_ITEMS


def test_remove_transfer_empty(empty_transfers):
    empty_transfers.remove_transfer(1)

    assert empty_transfers.data == []
