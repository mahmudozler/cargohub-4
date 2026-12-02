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
