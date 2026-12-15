import io
import json
import os
import sys
from collections import defaultdict, deque

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

# data_provider eerst importeren, anders krijg je een circular import (zoals in main.py)
from providers import auth_provider, data_provider  # pylint: disable=wrong-import-position
from models.shipments import Shipments  # pylint: disable=wrong-import-position
import main  # pylint: disable=wrong-import-position

# Kleine, vaste testdata: 3 shipments en hun items.
TEST_SHIPMENTS = [
    {"id": 1, "reference": "SHP-000001", "order_id": 1, "shipment_status": "Pending"},
    {"id": 2, "reference": "SHP-000002", "order_id": 2, "shipment_status": "Transit"},
    {"id": 3, "reference": "SHP-000003", "order_id": None, "shipment_status": "Delivered"},
]

TEST_SHIPMENT_ITEMS = [
    {"id": 1, "shipment_id": 1, "item_id": 10, "amount": 5},
    {"id": 2, "shipment_id": 1, "item_id": 11, "amount": 2},
    {"id": 3, "shipment_id": 2, "item_id": 10, "amount": 7},
]

# Een test-gebruiker die alles mag met shipments.
TEST_API_KEY = "test-key"
TEST_USERS = [
    {
        "api_key_hash": auth_provider.hash_key(TEST_API_KEY),
        "app": "test",
        "endpoint_access": {
            "shipments": {"get": True, "post": True, "put": True, "delete": True},
        },
    }
]


@pytest.fixture
def shipments(tmp_path, monkeypatch):
    """Maak een Shipments-model met de testdata in een tijdelijke map."""
    (tmp_path / "shipment.json").write_text(json.dumps(TEST_SHIPMENTS), encoding="utf-8")
    (tmp_path / "shipment_item.json").write_text(
        json.dumps(TEST_SHIPMENT_ITEMS), encoding="utf-8"
    )
    # de items van een shipment komen via data_provider, die moet ook de tijdelijke map gebruiken
    monkeypatch.setattr(data_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    return Shipments(str(tmp_path) + os.sep)


@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    """Zet de testdata en de test-gebruiker in een tijdelijke map voor de API."""
    (tmp_path / "shipment.json").write_text(json.dumps(TEST_SHIPMENTS), encoding="utf-8")
    (tmp_path / "shipment_item.json").write_text(
        json.dumps(TEST_SHIPMENT_ITEMS), encoding="utf-8"
    )
    (tmp_path / "inventory.json").write_text("[]", encoding="utf-8")
    (tmp_path / "user.json").write_text(json.dumps(TEST_USERS), encoding="utf-8")
    monkeypatch.setattr(data_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    monkeypatch.setattr(auth_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    # elke test begint met een lege rate limiter, anders krijg je na een paar verzoeken 429
    monkeypatch.setattr(main, "_request_times", defaultdict(deque))
    return tmp_path


def send_request(method, path, body=None):
    """Stuur een request naar de API zonder server en geef de statuscode terug."""
    if isinstance(body, bytes):
        data = body
    else:
        data = b"" if body is None else json.dumps(body).encode("utf-8")
    handler = main.ApiRequestHandler.__new__(main.ApiRequestHandler)
    handler.path = "/api/v1/" + path
    handler.command = method
    handler.request_version = "HTTP/1.1"
    handler.requestline = method + " " + handler.path
    handler.client_address = ("test", 0)
    handler.headers = {"API_KEY": TEST_API_KEY, "Content-Length": str(len(data))}
    handler.rfile = io.BytesIO(data)
    handler.wfile = io.BytesIO()
    getattr(handler, "do_" + method)()
    first_line = handler.wfile.getvalue().split(b"\r\n")[0]
    return int(first_line.split()[1])


def read_saved_shipments(data_folder):
    """Lees de shipments die echt in het bestand zijn opgeslagen."""
    return json.loads((data_folder / "shipment.json").read_text(encoding="utf-8"))


# get_shipments

def test_get_shipments_good(shipments):
    """Goed: alle 3 shipments komen terug, met hun items erbij."""
    result = shipments.get_shipments()

    assert len(result) == 3
    assert result[0]["reference"] == "SHP-000001"
    assert result[0]["items"] == [{"item_id": 10, "amount": 5}, {"item_id": 11, "amount": 2}]
    assert result[1]["items"] == [{"item_id": 10, "amount": 7}]


def test_get_shipments_no_items(shipments):
    """Shipment 3 heeft geen items, dus een lege lijst."""
    result = shipments.get_shipments()

    assert result[2]["items"] == []


# get_shipment

def test_get_shipment_good(shipments):
    """Goed: shipment 2 bestaat en komt terug met zijn items."""
    result = shipments.get_shipment(2)

    assert result["reference"] == "SHP-000002"
    assert result["items"] == [{"item_id": 10, "amount": 7}]


def test_get_shipment_bad_unknown_id(shipments):
    """Slecht: shipment 99 bestaat niet, dus None."""
    assert shipments.get_shipment(99) is None


# get_items_in_shipment

def test_get_items_in_shipment_good(shipments):
    """Goed: shipment 1 heeft 2 items."""
    result = shipments.get_items_in_shipment(1)

    assert result == [{"item_id": 10, "amount": 5}, {"item_id": 11, "amount": 2}]


def test_get_items_in_shipment_bad_unknown_id(shipments):
    """Slecht: shipment 99 bestaat niet, dus een lege lijst."""
    assert shipments.get_items_in_shipment(99) == []


# get_order_ids_in_shipment

def test_get_order_ids_in_shipment_good(shipments):
    """Goed: shipment 2 hoort bij order 2."""
    assert shipments.get_order_ids_in_shipment(2) == [2]


def test_get_order_ids_in_shipment_no_order(shipments):
    """Shipment 3 heeft geen order, dus een lege lijst."""
    assert shipments.get_order_ids_in_shipment(3) == []


def test_get_order_ids_in_shipment_bad_unknown_id(shipments):
    """Slecht: shipment 99 bestaat niet, dus een lege lijst."""
    assert shipments.get_order_ids_in_shipment(99) == []


# add_shipment (POST)

def test_add_shipment_good(shipments):
    """Goed: na toevoegen kan je shipment 4 opvragen."""
    shipments.add_shipment({"id": 4, "reference": "SHP-000004", "order_id": 3})

    result = shipments.get_shipment(4)
    assert result["reference"] == "SHP-000004"
    assert result["created_at"] != ""
    assert len(shipments.get_shipments()) == 4


def test_add_shipment_saved(shipments, tmp_path):
    """Goed: na save staat de nieuwe shipment ook in het bestand."""
    shipments.add_shipment({"id": 4, "reference": "SHP-000004", "order_id": 3})
    shipments.save()

    reloaded = Shipments(str(tmp_path) + os.sep)
    assert reloaded.get_shipment(4)["reference"] == "SHP-000004"


def test_add_shipment_bad_not_saved_without_save(shipments, tmp_path):
    """Slecht: zonder save komt de shipment niet in het bestand."""
    shipments.add_shipment({"id": 4, "reference": "SHP-000004", "order_id": 3})

    reloaded = Shipments(str(tmp_path) + os.sep)
    assert reloaded.get_shipment(4) is None


# update_shipment (PUT)

def test_update_shipment_good(shipments):
    """Goed: na wijzigen geeft get de nieuwe status terug."""
    shipments.update_shipment(
        1, {"id": 1, "reference": "SHP-000001", "order_id": 1, "shipment_status": "Delivered"}
    )

    result = shipments.get_shipment(1)
    assert result["shipment_status"] == "Delivered"
    assert result["updated_at"] != ""


def test_update_shipment_saved(shipments, tmp_path):
    """Goed: na save staat de wijziging ook in het bestand."""
    shipments.update_shipment(
        2, {"id": 2, "reference": "SHP-000002", "order_id": 2, "shipment_status": "Delivered"}
    )
    shipments.save()

    reloaded = Shipments(str(tmp_path) + os.sep)
    assert reloaded.get_shipment(2)["shipment_status"] == "Delivered"


def test_update_shipment_bad_unknown_id(shipments):
    """Slecht: shipment 99 bestaat niet, er verandert niks."""
    shipments.update_shipment(99, {"id": 99, "reference": "SHP-000099"})

    assert shipments.get_shipment(99) is None
    assert len(shipments.get_shipments()) == 3


# update_orders_in_shipment (PUT /shipments/{id}/orders)

def test_update_orders_in_shipment_good(shipments):
    """Goed: shipment 3 krijgt order 5."""
    shipments.update_orders_in_shipment(3, [5])

    assert shipments.get_order_ids_in_shipment(3) == [5]


def test_update_orders_in_shipment_empty_list(shipments):
    """Een lege lijst haalt de order weg bij shipment 1."""
    shipments.update_orders_in_shipment(1, [])

    assert shipments.get_order_ids_in_shipment(1) == []


def test_update_orders_in_shipment_bad_unknown_id(shipments):
    """Slecht: shipment 99 bestaat niet, er verandert niks."""
    shipments.update_orders_in_shipment(99, [5])

    assert shipments.get_order_ids_in_shipment(99) == []
    assert shipments.get_order_ids_in_shipment(1) == [1]


# remove_shipment (DELETE)

def test_remove_shipment_good(shipments):
    """Goed: na verwijderen is shipment 2 weg."""
    shipments.remove_shipment(2)

    assert shipments.get_shipment(2) is None
    assert len(shipments.get_shipments()) == 2


def test_remove_shipment_saved(shipments, tmp_path):
    """Goed: na save is shipment 2 ook uit het bestand weg."""
    shipments.remove_shipment(2)
    shipments.save()

    reloaded = Shipments(str(tmp_path) + os.sep)
    assert reloaded.get_shipment(2) is None


def test_remove_shipment_bad_unknown_id(shipments):
    """Slecht: shipment 99 bestaat niet, de andere 3 blijven staan."""
    shipments.remove_shipment(99)

    assert len(shipments.get_shipments()) == 3


# API statuscodes 200

def test_get_shipments_status_200(data_folder):
    assert send_request("GET", "shipments") == 200


def test_get_shipment_status_200(data_folder):
    assert send_request("GET", "shipments/2") == 200


def test_post_shipment_status_201(data_folder):
    status = send_request("POST", "shipments", {"id": 4, "reference": "SHP-000004", "order_id": 3})

    assert status == 201
    assert len(read_saved_shipments(data_folder)) == 4


def test_put_shipment_status_200(data_folder):
    status = send_request(
        "PUT", "shipments/2", {"id": 2, "reference": "SHP-000002", "shipment_status": "Delivered"}
    )

    assert status == 200
    assert read_saved_shipments(data_folder)[1]["shipment_status"] == "Delivered"


def test_put_shipment_orders_status_200(data_folder):
    assert send_request("PUT", "shipments/3/orders", [5]) == 200


def test_put_shipment_items_status_200(data_folder):
    assert send_request("PUT", "shipments/3/items", [{"item_id": 10, "amount": 1}]) == 200


def test_delete_shipment_status_200(data_folder):
    assert send_request("DELETE", "shipments/2") == 200
    assert len(read_saved_shipments(data_folder)) == 2


# API statuscodes 404

def test_get_shipment_bad_unknown_id_status_404(data_folder):
    assert send_request("GET", "shipments/99") == 404


def test_put_shipment_bad_unknown_id_status_404(data_folder):
    status = send_request("PUT", "shipments/99", {"id": 99, "reference": "SHP-000099"})

    assert status == 404
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_put_shipment_orders_bad_unknown_id_status_404(data_folder):
    assert send_request("PUT", "shipments/99/orders", [5]) == 404


def test_put_shipment_items_bad_unknown_id_status_404(data_folder):
    assert send_request("PUT", "shipments/99/items", [{"item_id": 10, "amount": 1}]) == 404


def test_put_shipment_bad_unknown_path_status_404(data_folder):
    assert send_request("PUT", "shipments/2/abc", [5]) == 404


def test_delete_shipment_bad_unknown_id_status_404(data_folder):
    status = send_request("DELETE", "shipments/99")

    assert status == 404
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


# API statuscodes 422

def test_get_shipment_bad_id_not_a_number_status_422(data_folder):
    assert send_request("GET", "shipments/abc") == 422


def test_put_shipment_bad_id_not_a_number_status_422(data_folder):
    status = send_request("PUT", "shipments/abc", {"id": 1, "reference": "SHP-000001"})

    assert status == 422
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_put_shipment_orders_bad_id_not_a_number_status_422(data_folder):
    assert send_request("PUT", "shipments/abc/orders", [5]) == 422


def test_delete_shipment_bad_id_not_a_number_status_422(data_folder):
    status = send_request("DELETE", "shipments/abc")

    assert status == 422
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_post_shipment_bad_json_status_422(data_folder):
    status = send_request("POST", "shipments", b"{geen json")

    assert status == 422
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_post_shipment_bad_body_not_an_object_status_422(data_folder):
    status = send_request("POST", "shipments", [1, 2, 3])

    assert status == 422
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_put_shipment_bad_json_status_422(data_folder):
    status = send_request("PUT", "shipments/2", b"{geen json")

    assert status == 422
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_put_shipment_orders_bad_body_not_a_list_status_422(data_folder):
    status = send_request("PUT", "shipments/1/orders", {"order_id": 5})

    assert status == 422
    assert read_saved_shipments(data_folder) == TEST_SHIPMENTS


def test_put_shipment_items_bad_json_status_422(data_folder):
    assert send_request("PUT", "shipments/1/items", b"{geen json") == 422
