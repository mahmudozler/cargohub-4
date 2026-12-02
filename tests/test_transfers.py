import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from providers import data_provider
from models.transfers import Transfers


TEST_TRANSFERS = [
    {"id": 1, "reference": "TR00001", "transfer_from": 10, "transfer_to": 20, "transfer_status": "Scheduled"},
    {"id": 2, "reference": "TR00002", "transfer_from": 20, "transfer_to": 10, "transfer_status": "Processed"},
    {"id": 3, "reference": "TR00003", "transfer_from": 30, "transfer_to": 10, "transfer_status": "Scheduled"},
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


@pytest.fixture
def transfers(tmp_path, monkeypatch):
    (tmp_path / "transfer.json").write_text(json.dumps(TEST_TRANSFERS), encoding="utf-8")
    (tmp_path / "transfer_item.json").write_text(json.dumps(TEST_TRANSFER_ITEMS), encoding="utf-8")
    monkeypatch.setattr(data_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    return Transfers(str(tmp_path) + os.sep)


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
