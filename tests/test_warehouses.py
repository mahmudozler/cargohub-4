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
