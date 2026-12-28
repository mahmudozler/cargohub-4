import json
import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from providers import data_provider
from models.orders import Orders
from database.models import Base, Order, OrderItem

TEST_ORDERS = [
    {"id": 1, "client_id": 10, "ship_to_client_id": 20, "bill_to_client_id": 30},
    {"id": 2, "client_id": 20, "ship_to_client_id": 10, "bill_to_client_id": 30},
    {"id": 3, "client_id": 30, "ship_to_client_id": 30, "bill_to_client_id": 30},
]

TEST_ORDER_ITEMS = [
    {"id": 1, "order_id": 1, "item_id": 10, "amount": 5, "unit_price": 12},
    {"id": 2, "order_id": 1, "item_id": 11, "amount": 2},
    {"id": 3, "order_id": 2, "item_id": 12, "amount": 7},
]

EXPECTED_ORDERS = [
    {**TEST_ORDERS[0], "items": [{"item_id": 10, "amount": 5}, {"item_id": 11, "amount": 2}]},
    {**TEST_ORDERS[1], "items": [{"item_id": 12, "amount": 7}]},
    {**TEST_ORDERS[2], "items": []},
]

TEST_INVENTORY = [
    {"item_id": 12, "location_id": 1, "quantity_on_hand": 50, "quantity_allocated": 7},
    {"item_id": 12, "location_id": 2, "quantity_on_hand": 10, "quantity_allocated": 0},
    {"item_id": 13, "location_id": 1, "quantity_on_hand": 50, "quantity_allocated": 0},
]

NEW_ORDER = {"id": 4, "client_id": 40, "ship_to_client_id": 40, "bill_to_client_id": 40}
UPDATED_ORDER_2 = {"id": 2, "client_id": 99, "ship_to_client_id": 10, "bill_to_client_id": 30}


@pytest.fixture
def make_empty_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False)


@pytest.fixture
def make_session(make_empty_session):
    with make_empty_session() as db:
        db.add_all(Order(**order) for order in TEST_ORDERS)
        db.add_all(OrderItem(**item) for item in TEST_ORDER_ITEMS)
        db.commit()
    return make_empty_session


@pytest.fixture
def inventory_file(tmp_path, monkeypatch):
    path = tmp_path / "inventory.json"
    path.write_text(json.dumps(TEST_INVENTORY), encoding="utf-8")
    monkeypatch.setattr(data_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    return path


@pytest.fixture
def orders(make_session, inventory_file):
    return Orders(make_session())


@pytest.fixture
def empty_orders(make_empty_session, inventory_file):
    return Orders(make_empty_session())


def same(order, expected):
    return all(order[key] == value for key, value in expected.items())


def same_orders(result, expected):
    return len(result) == len(expected) and all(map(same, result, expected))


def get_allocated_quantities(inventory_file):
    return [row["quantity_allocated"] for row in json.loads(inventory_file.read_text(encoding="utf-8"))]


def test_get_orders_good(orders):
    assert same_orders(orders.get_orders(), EXPECTED_ORDERS)


def test_get_orders_bad_empty_table(empty_orders):
    assert empty_orders.get_orders() == []


def test_get_order_good(orders):
    assert same(orders.get_order(2), EXPECTED_ORDERS[1])


def test_get_order_good_without_items(orders):
    assert orders.get_order(3)["items"] == []


def test_get_order_bad_unknown_id(orders):
    assert orders.get_order(999) is None


def test_get_items_in_order_good(orders):
    assert orders.get_items_in_order(1) == EXPECTED_ORDERS[0]["items"]


def test_get_items_in_order_bad_unknown_id(orders):
    assert orders.get_items_in_order(999) == []


def test_get_orders_for_client_good(orders):
    assert same_orders(orders.get_orders_for_client(20), EXPECTED_ORDERS[:2])


def test_get_orders_for_client_good_no_duplicates(orders):
    assert same_orders(orders.get_orders_for_client(30), EXPECTED_ORDERS)


def test_get_orders_for_client_bad_unknown_id(orders):
    assert orders.get_orders_for_client(999) == []


def test_add_order_good(orders, make_session):
    items = [{"item_id": 10, "amount": 3, "unit_price": 1.5}]
    orders.add_order({**NEW_ORDER, "items": items})

    new_order = Orders(make_session()).get_order(4)
    assert same(new_order, {**NEW_ORDER, "items": [{"item_id": 10, "amount": 3}]})
    assert new_order["created_at"].endswith("Z")
    assert new_order["updated_at"] == new_order["created_at"]
    with make_session() as db:
        assert float(db.get(OrderItem, 4).unit_price) == 1.5


def test_add_order_good_with_dates(orders):
    orders.add_order({**NEW_ORDER, "order_date": "2025-03-05T04:42:29Z", "request_date": None})

    new_order = orders.get_order(4)
    assert new_order["order_date"] == "2025-03-05T04:42:29Z"
    assert new_order["request_date"] is None


def test_add_order_good_without_items(orders):
    orders.add_order(dict(NEW_ORDER))
    assert orders.get_order(4)["items"] == []


def test_add_order_bad_existing_id(orders):
    with pytest.raises(IntegrityError):
        orders.add_order({**NEW_ORDER, "id": 1, "items": [{"item_id": 10, "amount": 3}]})
    assert same_orders(orders.get_orders(), EXPECTED_ORDERS)


def test_add_order_bad_item_without_amount(orders):
    with pytest.raises(KeyError):
        orders.add_order({**NEW_ORDER, "items": [{"item_id": 10}]})
    assert orders.get_order(4) is None


def test_update_order_good(orders, make_session):
    orders.update_order(2, dict(UPDATED_ORDER_2))

    reloaded = Orders(make_session())
    assert same(reloaded.get_order(2), UPDATED_ORDER_2)
    assert reloaded.get_order(2)["updated_at"] is not None
    assert same(reloaded.get_order(1), EXPECTED_ORDERS[0])


def test_update_order_good_keeps_items(orders, inventory_file):
    orders.update_order(2, dict(UPDATED_ORDER_2))

    assert orders.get_items_in_order(2) == [{"item_id": 12, "amount": 7}]
    assert get_allocated_quantities(inventory_file) == [7, 0, 0]


def test_update_order_good_with_items(orders, inventory_file):
    orders.update_order(2, {**UPDATED_ORDER_2, "items": [{"item_id": 12, "amount": 9}]})

    assert orders.get_order(2)["client_id"] == 99
    assert orders.get_items_in_order(2) == [{"item_id": 12, "amount": 9}]
    assert get_allocated_quantities(inventory_file) == [9, 0, 0]


def test_update_order_bad_unknown_id(orders, inventory_file):
    assert orders.update_order(99, {"id": 99, "items": [{"item_id": 12, "amount": 1}]}) is None
    assert same_orders(orders.get_orders(), EXPECTED_ORDERS)
    assert get_allocated_quantities(inventory_file) == [7, 0, 0]


def test_update_items_in_order_good(orders, inventory_file):
    orders.update_items_in_order(2, [{"item_id": 13, "amount": 4}])

    assert orders.get_items_in_order(2) == [{"item_id": 13, "amount": 4}]
    assert orders.get_items_in_order(1) == EXPECTED_ORDERS[0]["items"]
    assert get_allocated_quantities(inventory_file) == [0, 0, 4]


def test_update_items_in_order_bad_unknown_id(orders, inventory_file):
    assert orders.update_items_in_order(99, [{"item_id": 12, "amount": 1}]) is None
    assert orders.get_items_in_order(99) == []
    assert get_allocated_quantities(inventory_file) == [7, 0, 0]


def test_remove_order_good(orders, make_session):
    orders.remove_order(2)

    reloaded = Orders(make_session())
    assert reloaded.get_order(2) is None
    assert reloaded.get_items_in_order(2) == []
    assert len(reloaded.get_orders()) == 2


def test_remove_order_bad_unknown_id(orders):
    orders.remove_order(99)
    assert same_orders(orders.get_orders(), EXPECTED_ORDERS)
