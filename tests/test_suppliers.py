import io
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from providers import auth_provider, data_provider  # pylint: disable=wrong-import-position
from models.suppliers import Suppliers  # pylint: disable=wrong-import-position
import main  # pylint: disable=wrong-import-position

# Kleine, vaste testdata: 3 suppliers.
TEST_SUPPLIERS = [
    {"id": 1, "code": "SUP-0001", "name": "FrieslandCampina", "city": "Amersfoort"},
    {"id": 2, "code": "SUP-0002", "name": "Unilever", "city": "Rotterdam"},
    {"id": 3, "code": "SUP-0003", "name": "Heineken", "city": "Amsterdam"},
]

# Een test-gebruiker die alles mag met suppliers.
TEST_API_KEY = "test-key"
TEST_USERS = [
    {
        "api_key_hash": auth_provider.hash_key(TEST_API_KEY),
        "app": "test",
        "endpoint_access": {
            "suppliers": {"get": True, "post": True, "put": True, "delete": True},
        },
    }
]


@pytest.fixture
def suppliers(tmp_path):
    """Maak een Suppliers-model met de 3 test-suppliers in een tijdelijke map."""
    (tmp_path / "supplier.json").write_text(json.dumps(TEST_SUPPLIERS), encoding="utf-8")
    return Suppliers(str(tmp_path) + os.sep)


@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    """Zet de test-suppliers en de test-gebruiker in een tijdelijke map voor de API."""
    (tmp_path / "supplier.json").write_text(json.dumps(TEST_SUPPLIERS), encoding="utf-8")
    (tmp_path / "user.json").write_text(json.dumps(TEST_USERS), encoding="utf-8")
    monkeypatch.setattr(data_provider, "ROOT_PATH", str(tmp_path) + os.sep)
    monkeypatch.setattr(auth_provider, "ROOT_PATH", str(tmp_path) + os.sep)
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


def read_saved_suppliers(data_folder):
    """Lees de suppliers die echt in het bestand zijn opgeslagen."""
    return json.loads((data_folder / "supplier.json").read_text(encoding="utf-8"))


# get_suppliers

def test_get_suppliers_good(suppliers):
    """Goed: alle suppliers komen terug."""
    assert suppliers.get_suppliers() == TEST_SUPPLIERS


def test_get_suppliers_bad_empty_file(tmp_path):
    """Slecht: een leeg bestand geeft een lege lijst (geen fout)."""
    (tmp_path / "supplier.json").write_text("[]", encoding="utf-8")
    assert Suppliers(str(tmp_path) + os.sep).get_suppliers() == []


# get_supplier

def test_get_supplier_good(suppliers):
    """Goed: supplier 2 bestaat en komt terug."""
    assert suppliers.get_supplier(2) == TEST_SUPPLIERS[1]


def test_get_supplier_bad_unknown_id(suppliers):
    """Slecht: supplier 99 bestaat niet, dus None."""
    assert suppliers.get_supplier(99) is None


# add_supplier (POST)

def test_add_supplier_good(suppliers):
    """Goed: na toevoegen kan je supplier 4 opvragen."""
    suppliers.add_supplier({"id": 4, "code": "SUP-0004", "name": "Philips", "city": "Eindhoven"})

    result = suppliers.get_supplier(4)
    assert result["name"] == "Philips"
    assert result["created_at"] != ""
    assert len(suppliers.get_suppliers()) == 4


def test_add_supplier_saved(suppliers, tmp_path):
    """Goed: na save staat de nieuwe supplier ook in het bestand."""
    suppliers.add_supplier({"id": 4, "code": "SUP-0004", "name": "Philips", "city": "Eindhoven"})
    suppliers.save()

    reloaded = Suppliers(str(tmp_path) + os.sep)
    assert reloaded.get_supplier(4)["name"] == "Philips"


def test_add_supplier_bad_not_saved_without_save(suppliers, tmp_path):
    """Slecht: zonder save komt de supplier niet in het bestand."""
    suppliers.add_supplier({"id": 4, "code": "SUP-0004", "name": "Philips", "city": "Eindhoven"})

    reloaded = Suppliers(str(tmp_path) + os.sep)
    assert reloaded.get_supplier(4) is None


# update_supplier (PUT)

def test_update_supplier_good(suppliers):
    """Goed: na wijzigen geeft get de nieuwe stad terug."""
    suppliers.update_supplier(2, {"id": 2, "code": "SUP-0002", "name": "Unilever", "city": "Utrecht"})

    result = suppliers.get_supplier(2)
    assert result["city"] == "Utrecht"
    assert result["updated_at"] != ""


def test_update_supplier_saved(suppliers, tmp_path):
    """Goed: na save staat de wijziging ook in het bestand."""
    suppliers.update_supplier(2, {"id": 2, "code": "SUP-0002", "name": "Unilever", "city": "Utrecht"})
    suppliers.save()

    reloaded = Suppliers(str(tmp_path) + os.sep)
    assert reloaded.get_supplier(2)["city"] == "Utrecht"


def test_update_supplier_bad_unknown_id(suppliers):
    """Slecht: supplier 99 bestaat niet, er verandert niks."""
    suppliers.update_supplier(99, {"id": 99, "code": "SUP-0099", "name": "Onbekend"})

    assert suppliers.get_supplier(99) is None
    assert len(suppliers.get_suppliers()) == 3


# remove_supplier (DELETE)

def test_remove_supplier_good(suppliers):
    """Goed: na verwijderen is supplier 2 weg."""
    suppliers.remove_supplier(2)

    assert suppliers.get_supplier(2) is None
    assert len(suppliers.get_suppliers()) == 2


def test_remove_supplier_saved(suppliers, tmp_path):
    """Goed: na save is supplier 2 ook uit het bestand weg."""
    suppliers.remove_supplier(2)
    suppliers.save()

    reloaded = Suppliers(str(tmp_path) + os.sep)
    assert reloaded.get_supplier(2) is None


def test_remove_supplier_bad_unknown_id(suppliers):
    """Slecht: supplier 99 bestaat niet, de andere 3 blijven staan."""
    suppliers.remove_supplier(99)

    assert len(suppliers.get_suppliers()) == 3


# API: POST /suppliers

def test_post_supplier_saved(data_folder):
    """Goed: POST geeft 201 en de nieuwe supplier staat in het bestand."""
    new_supplier = {"id": 4, "code": "SUP-0004", "name": "Philips", "city": "Eindhoven"}

    status = send_request("POST", "suppliers", new_supplier)

    saved = read_saved_suppliers(data_folder)
    assert status == 201
    assert len(saved) == 4
    assert saved[3]["name"] == "Philips"


# API: PUT /suppliers/{id}

def test_put_supplier_saved(data_folder):
    """Goed: PUT geeft 200 en de nieuwe stad staat in het bestand."""
    changed_supplier = {"id": 2, "code": "SUP-0002", "name": "Unilever", "city": "Utrecht"}

    status = send_request("PUT", "suppliers/2", changed_supplier)

    saved = read_saved_suppliers(data_folder)
    assert status == 200
    assert len(saved) == 3
    assert saved[1]["city"] == "Utrecht"


# API: DELETE /suppliers/{id}

def test_delete_supplier_saved(data_folder):
    """Goed: DELETE geeft 200 en supplier 2 is uit het bestand weg."""
    status = send_request("DELETE", "suppliers/2")

    saved = read_saved_suppliers(data_folder)
    assert status == 200
    assert len(saved) == 2
    assert [supplier["id"] for supplier in saved] == [1, 3]


# API: onbekend id

def test_put_supplier_bad_unknown_id(data_folder):
    """Slecht: PUT op supplier 99 verandert niks in het bestand."""
    send_request("PUT", "suppliers/99", {"id": 99, "code": "SUP-0099", "name": "Onbekend"})

    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS


def test_delete_supplier_bad_unknown_id(data_folder):
    """Slecht: DELETE op supplier 99 verandert niks in het bestand."""
    send_request("DELETE", "suppliers/99")

    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS


def test_get_suppliers_status_200(data_folder):
    assert send_request("GET", "suppliers") == 200


def test_get_supplier_status_200(data_folder):
    assert send_request("GET", "suppliers/2") == 200


def test_get_supplier_bad_unknown_id_status_404(data_folder):
    assert send_request("GET", "suppliers/99") == 404


def test_get_supplier_bad_id_not_a_number_status_422(data_folder):
    assert send_request("GET", "suppliers/abc") == 422


def test_get_supplier_bad_unknown_path_status_404(data_folder):
    assert send_request("GET", "suppliers/2/abc") == 404


def test_put_supplier_bad_unknown_id_status_404(data_folder):
    status = send_request("PUT", "suppliers/99", {"id": 99, "code": "SUP-0099"})

    assert status == 404


def test_put_supplier_bad_id_not_a_number_status_422(data_folder):
    status = send_request("PUT", "suppliers/abc", {"id": 1, "code": "SUP-0001"})

    assert status == 422
    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS


def test_delete_supplier_bad_unknown_id_status_404(data_folder):
    assert send_request("DELETE", "suppliers/99") == 404


def test_delete_supplier_bad_id_not_a_number_status_422(data_folder):
    status = send_request("DELETE", "suppliers/abc")

    assert status == 422
    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS


def test_post_supplier_bad_json_status_422(data_folder):
    status = send_request("POST", "suppliers", b"{geen json")

    assert status == 422
    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS


def test_post_supplier_bad_body_not_an_object_status_422(data_folder):
    status = send_request("POST", "suppliers", [1, 2, 3])

    assert status == 422
    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS


def test_put_supplier_bad_json_status_422(data_folder):
    status = send_request("PUT", "suppliers/2", b"{geen json")

    assert status == 422
    assert read_saved_suppliers(data_folder) == TEST_SUPPLIERS
