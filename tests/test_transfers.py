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
def make_empty_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False)


@pytest.fixture
def make_session(make_empty_session):
    with make_empty_session() as db:
        db.add_all(Transfer(**transfer) for transfer in TEST_TRANSFERS)
        db.add_all(TransferItem(**item) for item in TEST_TRANSFER_ITEMS)
        db.commit()
    return make_empty_session


@pytest.fixture
def inventory_file(tmp_path, monkeypatch):
    path = tmp_path / "inventory.json"
    path.write_text(json.dumps(TEST_INVENTORY), encoding="utf-8")
    monkeypatch.setattr(data_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    return path


@pytest.fixture
def transfers(make_session, inventory_file):
    return Transfers(make_session())


def same(transfer, expected):
    return all(transfer[key] == value for key, value in expected.items())


def same_transfers(result, expected):
    return len(result) == len(expected) and all(map(same, result, expected))


def get_stock(inventory_file):
    return {
        (row["item_id"], row["location_id"]): row["quantity_on_hand"]
        for row in json.loads(inventory_file.read_text(encoding="utf-8"))
    }


def test_get_transfers_good(transfers):
    assert same_transfers(transfers.get_transfers(), EXPECTED_TRANSFERS)


def test_get_transfers_bad_empty_table(make_empty_session):
    assert Transfers(make_empty_session()).get_transfers() == []


def test_get_transfer_good(transfers):
    assert same(transfers.get_transfer(2), EXPECTED_TRANSFERS[1])


def test_get_transfer_good_without_items(transfers):
    assert transfers.get_transfer(3)["items"] == []


def test_get_transfer_bad_unknown_id(transfers):
    assert transfers.get_transfer(99) is None


def test_get_items_in_transfer_good(transfers):
    assert transfers.get_items_in_transfer(1) == EXPECTED_TRANSFERS[0]["items"]


def test_get_items_in_transfer_bad_unknown_id(transfers):
    assert transfers.get_items_in_transfer(99) == []


def test_add_transfer_good(transfers, make_session):
    items = [{"item_id": 10, "amount": 3}]
    transfers.add_transfer({**NEW_TRANSFER, "transfer_status": "Processed", "items": items})

    new_transfer = Transfers(make_session()).get_transfer(4)
    assert same(new_transfer, {**NEW_TRANSFER, "transfer_status": "Scheduled", "items": items})
    assert new_transfer["created_at"].endswith("Z")
    assert new_transfer["updated_at"] == new_transfer["created_at"]


def test_add_transfer_good_without_items(transfers):
    transfers.add_transfer(dict(NEW_TRANSFER))
    assert transfers.get_transfer(4)["items"] == []


def test_add_transfer_bad_existing_id(transfers):
    with pytest.raises(IntegrityError):
        transfers.add_transfer({**NEW_TRANSFER, "id": 1, "items": [{"item_id": 10, "amount": 3}]})
    assert same_transfers(transfers.get_transfers(), EXPECTED_TRANSFERS)


def test_add_transfer_bad_item_without_amount(transfers):
    with pytest.raises(KeyError):
        transfers.add_transfer({**NEW_TRANSFER, "items": [{"item_id": 10}]})
    assert transfers.get_transfer(4) is None


def test_update_transfer_good(transfers, make_session):
    items = [{"item_id": 20, "amount": 1}]
    transfers.update_transfer(2, {**UPDATED_TRANSFER_2, "items": items})

    reloaded = Transfers(make_session())
    assert same(reloaded.get_transfer(2), {**UPDATED_TRANSFER_2, "items": items})
    assert reloaded.get_transfer(2)["updated_at"] is not None
    assert same(reloaded.get_transfer(1), EXPECTED_TRANSFERS[0])


def test_update_transfer_good_keeps_items(transfers):
    transfers.update_transfer(2, dict(UPDATED_TRANSFER_2))
    assert transfers.get_items_in_transfer(2) == [{"item_id": 12, "amount": 7}]


def test_update_transfer_bad_unknown_id(transfers):
    assert transfers.update_transfer(99, {"id": 99, "items": [{"item_id": 10, "amount": 1}]}) is None
    assert transfers.get_items_in_transfer(99) == []
    assert same_transfers(transfers.get_transfers(), EXPECTED_TRANSFERS)


def test_commit_transfer_good(transfers, make_session, inventory_file):
    assert transfers.commit_transfer(1) is True

    committed = Transfers(make_session()).get_transfer(1)
    assert same(committed, {**EXPECTED_TRANSFERS[0], "transfer_status": "Processed"})
    assert get_stock(inventory_file) == {(10, 100): 45, (10, 200): 6, (11, 100): 18, (11, 200): 2}


def test_commit_transfer_bad_unknown_id(transfers, inventory_file):
    assert transfers.commit_transfer(99) is False
    assert json.loads(inventory_file.read_text(encoding="utf-8")) == TEST_INVENTORY


def test_commit_transfer_bad_missing_inventory(transfers, inventory_file):
    inventory_file.unlink()
    with pytest.raises(FileNotFoundError):
        transfers.commit_transfer(1)
    assert transfers.get_transfer(1)["transfer_status"] == "Scheduled"


def test_remove_transfer_good(transfers, make_session):
    transfers.remove_transfer(1)

    reloaded = Transfers(make_session())
    assert reloaded.get_transfer(1) is None
    assert reloaded.get_items_in_transfer(1) == []
    assert same_transfers(reloaded.get_transfers(), EXPECTED_TRANSFERS[1:])


def test_remove_transfer_bad_unknown_id(transfers):
    transfers.remove_transfer(99)
    assert same_transfers(transfers.get_transfers(), EXPECTED_TRANSFERS)
