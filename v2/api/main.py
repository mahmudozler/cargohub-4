import http.server
import json
import socketserver
import sys
import traceback
import time
from collections import defaultdict, deque


from models.clients import Clients
from processors import notification_processor
from providers import auth_provider, data_provider
from database.database import SessionLocal

# Max grootte van een requestbody
MAX_BODY_SIZE = 1_000_000

# Rate limiting: max verzoeken per 60 seconden per IPadres. Daarboven > 429.
RATE_LIMIT_REQUESTS = 100
RATE_LIMIT_WINDOW_SEC = 60
_request_times = defaultdict(deque)  # tijdstippen van de laatste verzoeken

class ApiRequestHandler(http.server.BaseHTTPRequestHandler):

    def rate_limited(self):
        """Stuurt 429 als dit IPadres te veel verzoeken doet en geeft dan True."""
        now = time.monotonic()
        times = _request_times[self.client_address[0]]
        while times and now - times[0] > RATE_LIMIT_WINDOW_SEC:
            times.popleft()  # verzoeken ouder dan het venster tellen niet meer mee
        if len(times) >= RATE_LIMIT_REQUESTS:
            retry_after = int(RATE_LIMIT_WINDOW_SEC - (now - times[0])) + 1
            self.send_response(429)
            self.send_header("Content-type", "application/json")
            self.send_header("Retry-After", str(retry_after))
            self.end_headers()
            message = f"Te veel verzoeken, probeer het over {retry_after} seconden opnieuw"
            self.wfile.write(json.dumps({"error": message}).encode("utf-8"))
            return True
        times.append(now)
        return False

    def send_json(self, data):
        """Stuur data terug als json met status 200."""
        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def read_json_body(self):
        """Lees de json uit de body. Geeft None als er geen geldige jsonbody is."""
        try:
            content_length = int(self.headers["Content-Length"])
            body = json.loads(self.rfile.read(content_length).decode())
        except (TypeError, ValueError):
            return None
        return body if isinstance(body, dict) else None

    def body_too_large(self):
        """Stuurt 413 als debody groter is dan MAX_BODY_SIZE."""
        length_text = self.headers.get("Content-Length")
        if length_text is None:
            return False
        try:
            length = int(length_text)
        except ValueError:
            length = -1
        if length < 0:
            self.send_error_json(400, "Ongeldige Content-Length")
            return True
        if length > MAX_BODY_SIZE:
            self.send_error_json(413, f"De body mag maximaal {MAX_BODY_SIZE} bytes zijn")
            return True
        return False

    def send_error_json(self, status, message):
        """Stuur een foutmelding terug."""
        self.send_response(status)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"error": message}).encode("utf-8"))

    def find_record(self, id_text, find, name):
        """Zoek een record op id. Stuurt zelf 422 of 404 en geeft dan None."""
        if not id_text.isdigit():
            self.send_error_json(422, f"Het id van {name} moet een getal zijn")
            return None
        record = find(int(id_text))
        if record is None:
            self.send_error_json(404, f"{name} {id_text} bestaat niet")
        return record

    def handle_get_orders(self, paths):
        parts = len(paths)
        if parts == 1:
            self.send_json(data_provider.fetch_order_pool().get_orders())
        elif parts == 2:
            order_id = int(paths[1])
            self.send_json(data_provider.fetch_order_pool().get_order(order_id))
        elif parts == 3 and paths[2] == "items":
            order_id = int(paths[1])
            self.send_json(data_provider.fetch_order_pool().get_items_in_order(order_id))
        else:
            self.send_response(404)
            self.end_headers()

    def handle_get_transfers(self, paths):
        parts = len(paths)
        if parts == 1:
            self.send_json(data_provider.fetch_transfer_pool().get_transfers())
        elif parts == 2:
            transfer_id = int(paths[1])
            self.send_json(data_provider.fetch_transfer_pool().get_transfer(transfer_id))
        elif parts == 3 and paths[2] == "items":
            transfer_id = int(paths[1])
            self.send_json(data_provider.fetch_transfer_pool().get_items_in_transfer(transfer_id))
        else:
            self.send_response(404)
            self.end_headers()

    def handle_get_warehouses(self, paths):
        parts = len(paths)
        if parts == 1:
            self.send_json(data_provider.fetch_warehouse_pool().get_warehouses())
        elif parts == 2:
            warehouse_id = int(paths[1])
            self.send_json(data_provider.fetch_warehouse_pool().get_warehouse(warehouse_id))
        elif parts == 3 and paths[2] == "locations":
            warehouse_id = int(paths[1])
            self.send_json(data_provider.fetch_location_pool().get_locations_in_warehouse(warehouse_id))
        else:
            self.send_response(404)
            self.end_headers()

    def handle_post_warehouses(self):
        warehouses = data_provider.fetch_warehouse_pool()
        warehouses.add_warehouse(self.read_json_body())
        warehouses.save()
        self.send_response(201)
        self.end_headers()

    def handle_put_warehouses(self, paths):
        if len(paths) != 2:
            self.send_response(404)
            self.end_headers()
            return
        warehouses = data_provider.fetch_warehouse_pool()
        warehouses.update_warehouse(int(paths[1]), self.read_json_body())
        warehouses.save()
        self.send_response(200)
        self.end_headers()

    def handle_delete_warehouses(self, paths):
        warehouses = data_provider.fetch_warehouse_pool()
        warehouses.remove_warehouse(int(paths[1]))
        warehouses.save()
        self.send_response(200)
        self.end_headers()

    def handle_post_orders(self):
        orders = data_provider.fetch_order_pool()
        orders.add_order(self.read_json_body())
        orders.save()
        self.send_response(201)
        self.end_headers()

    def handle_put_orders(self, paths):
        parts = len(paths)
        orders = data_provider.fetch_order_pool()
        if parts == 2:
            orders.update_order(int(paths[1]), self.read_json_body())
        elif parts == 3 and paths[2] == "items":
            orders.update_items_in_order(int(paths[1]), self.read_json_body())
        else:
            self.send_response(404)
            self.end_headers()
            return
        orders.save()
        self.send_response(200)
        self.end_headers()

    def handle_delete_orders(self, paths):
        orders = data_provider.fetch_order_pool()
        orders.remove_order(int(paths[1]))
        orders.save()
        self.send_response(200)
        self.end_headers()

    def handle_post_transfers(self):
        transfers = data_provider.fetch_transfer_pool()
        transfer = self.read_json_body()
        transfers.add_transfer(transfer)
        transfers.save()
        notification_processor.push(f"Scheduled batch transfer {transfer['id']}")
        self.send_response(201)
        self.end_headers()

    def handle_put_transfers(self, paths):
        parts = len(paths)
        transfers = data_provider.fetch_transfer_pool()
        if parts == 2:
            transfers.update_transfer(int(paths[1]), self.read_json_body())
            transfers.save()
        elif parts == 3 and paths[2] == "commit":
            transfer_id = int(paths[1])
            if not transfers.commit_transfer(transfer_id):
                self.send_error_json(404, f"transfer {transfer_id} bestaat niet")
                return
            transfers.save()
            notification_processor.push(f"Processed batch transfer with id:{transfer_id}")
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()

    def handle_delete_transfers(self, paths):
        transfers = data_provider.fetch_transfer_pool()
        transfers.remove_transfer(int(paths[1]))
        transfers.save()
        self.send_response(200)
        self.end_headers()

    def handle_get_items(self, paths):
        """Handel GET /items, /items/{id}, /items/{id}/inventory en .../inventory/totals af."""
        parts = len(paths)
        if parts == 1:
            self.send_json(data_provider.fetch_item_pool().get_items())
            return
        item = self.find_record(paths[1], data_provider.fetch_item_pool().get_item, "item")
        if item is None:
            return
        if parts == 2:
            self.send_json(item)
        elif parts == 3 and paths[2] == "inventory":
            inventories = data_provider.fetch_inventory_pool().get_inventories_for_item(item["id"])
            self.send_json(inventories)
        elif parts == 4 and paths[2] == "inventory" and paths[3] == "totals":
            totals = data_provider.fetch_inventory_pool().get_inventory_totals_for_item(item["id"])
            self.send_json(totals)
        else:
            self.send_error_json(404, "Dit pad bestaat niet")

    def handle_get_item_lines(self, paths):
        """Handel GET /item_lines, /item_lines/{id} en /item_lines/{id}/items af."""
        parts = len(paths)
        if parts == 1:
            self.send_json(data_provider.fetch_item_line_pool().get_item_lines())
            return
        item_line = self.find_record(paths[1], data_provider.fetch_item_line_pool().get_item_line, "item line")
        if item_line is None:
            return
        if parts == 2:
            self.send_json(item_line)
        elif parts == 3 and paths[2] == "items":
            self.send_json(data_provider.fetch_item_pool().get_items_for_item_line(item_line["id"]))
        else:
            self.send_error_json(404, "Dit pad bestaat niet")

    def handle_get_suppliers(self, paths):
        """Handel GET /suppliers, /suppliers/{id} en /suppliers/{id}/items af."""
        parts = len(paths)
        suppliers = data_provider.fetch_supplier_pool()
        if parts == 1:
            self.send_json(suppliers.get_suppliers())
            return
        supplier = self.find_record(paths[1], suppliers.get_supplier, "supplier")
        if supplier is None:
            return
        if parts == 2:
            self.send_json(supplier)
        elif parts == 3 and paths[2] == "items":
            self.send_json(data_provider.fetch_item_pool().get_items_for_supplier(supplier["id"]))
        else:
            self.send_error_json(404, "Dit pad bestaat niet")

    def handle_get_shipments(self, paths):
        """Handel GET /shipments, /shipments/{id}, /shipments/{id}/orders en /shipments/{id}/items af."""
        parts = len(paths)
        shipments = data_provider.fetch_shipment_pool()
        if parts == 1:
            self.send_json(shipments.get_shipments())
            return
        shipment = self.find_record(paths[1], shipments.get_shipment, "shipment")
        if shipment is None:
            return
        if parts == 2:
            self.send_json(shipment)
        elif parts == 3 and paths[2] == "orders":
            self.send_json(shipments.get_order_ids_in_shipment(shipment["id"]))
        elif parts == 3 and paths[2] == "items":
            self.send_json(shipments.get_items_in_shipment(shipment["id"]))
        else:
            self.send_error_json(404, "Dit pad bestaat niet")

    def handle_get_item_types(self, paths):
        """Handel GET /item_types, /item_types/{id} en /item_types/{id}/items af."""
        parts = len(paths)
        if parts == 1:
            self.send_json(data_provider.fetch_item_type_pool().get_item_types())
            return
        item_type = self.find_record(paths[1], data_provider.fetch_item_type_pool().get_item_type, "item type")
        if item_type is None:
            return
        if parts == 2:
            self.send_json(item_type)
        elif parts == 3 and paths[2] == "items":
            self.send_json(data_provider.fetch_item_pool().get_items_for_item_type(item_type["id"]))
        else:
            self.send_error_json(404, "Dit pad bestaat niet")

    def handle_get_version_1(self, paths, user):
        if not auth_provider.has_access(user, paths, "get"):
            self.send_response(403)
            self.end_headers()
            return
        if paths[0] == "warehouses":
            self.handle_get_warehouses(paths)
        elif paths[0] == "locations":
            parts = len(paths)
            match parts:
                case 1:
                    locations = data_provider.fetch_location_pool().get_locations()
                    self.send_json(locations)
                case 2:
                    location_id = int(paths[1])
                    location = data_provider.fetch_location_pool().get_location(location_id)
                    self.send_json(location)
                case _:
                    self.send_response(404)
                    self.end_headers()
        elif paths[0] == "transfers":
            self.handle_get_transfers(paths)
        elif paths[0] == "items":
            self.handle_get_items(paths)
        elif paths[0] == "item_lines":
            self.handle_get_item_lines(paths)
        elif paths[0] == "item_groups":
            parts = len(paths)
            match parts:
                case 1:
                    item_groups = data_provider.fetch_item_group_pool().get_item_groups()
                    self.send_response(200)
                    self.send_header("Content-type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(item_groups).encode("utf-8"))
                case 2:
                    item_group_id = int(paths[1])
                    item_group = data_provider.fetch_item_group_pool().get_item_group(item_group_id)
                    self.send_response(200)
                    self.send_header("Content-type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(item_group).encode("utf-8"))
                case 3:
                    if paths[2] == "items":
                        item_group_id = int(paths[1])
                        items = data_provider.fetch_item_pool().get_items_for_item_group(item_group_id)
                        self.send_response(200)
                        self.send_header("Content-type", "application/json")
                        self.end_headers()
                        self.wfile.write(json.dumps(items).encode("utf-8"))
                    else:
                        self.send_response(404)
                        self.end_headers()
                case _:
                    self.send_response(404)
                    self.end_headers()
        elif paths[0] == "item_types":
            self.handle_get_item_types(paths)
        elif paths[0] == "inventories":
            parts = len(paths)
            match parts:
                case 1:
                    inventories = data_provider.fetch_inventory_pool().get_inventories()
                    self.send_response(200)
                    self.send_header("Content-type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(inventories).encode("utf-8"))
                case 2:
                    # Inventory rows are keyed on a composite (item_id, location_id)
                    # in the new schema, so a single surrogate id has no meaning.
                    self.send_response(404)
                    self.end_headers()
                case _:
                    self.send_response(404)
                    self.end_headers()
        elif paths[0] == "suppliers":
            self.handle_get_suppliers(paths)
        elif paths[0] == "orders":
            self.handle_get_orders(paths)
        elif paths[0] == "clients":
            parts = len(paths)
            match parts:
                case 1:
                    client_pool = Clients(SessionLocal())
                    clients = client_pool.get_clients()

                    self.send_response(200)
                    self.send_header("Content-type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(clients).encode("utf-8"))
                case 2:
                    client_id = int(paths[1])
                    client_pool = Clients(SessionLocal())
                    client = client_pool.get_client(client_id)

                    if client is None:
                        self.send_response(404)
                        self.end_headers()
                        return

                    self.send_response(200)
                    self.send_header("Content-type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(client).encode("utf-8"))
                case 3:
                    if paths[2] == "orders":
                        client_id = int(paths[1])
                        orders = data_provider.fetch_order_pool().get_orders_for_client(client_id)
                        self.send_json(orders)
                    else:
                        self.send_response(404)
                        self.end_headers()
                case _:
                    self.send_response(404)
                    self.end_headers()
        elif paths[0] == "shipments":
            self.handle_get_shipments(paths)
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self):
        if self.rate_limited():
            return
        api_key = self.headers.get("API_KEY")
        user = auth_provider.get_user(api_key)
        if user is None:
            self.send_response(401)
            self.end_headers()
        else:
            try:
                paths = self.path.split("/")
                if len(paths) > 3 and paths[1] == "api" and paths[2] == "v1":
                    self.handle_get_version_1(paths[3:], user)
            except Exception:  # pylint: disable=broad-exception-caught  # any error -> 500
                self.send_response(500)
                self.end_headers()

    def handle_post_items(self):
        """POST /items: controleert de velden, voegt het item toe en slaat het op."""
        items = data_provider.fetch_item_pool()
        item = self.read_json_body()
        if item is None:
            self.send_error_json(422, "De body moet geldige JSON zijn")
            return
        missing = items.get_missing_fields(item)
        if missing:
            self.send_error_json(422, f"Deze velden ontbreken: {', '.join(missing)}")
            return
        items.add_item(item)
        items.save()
        self.send_response(201)
        self.end_headers()

    def handle_post_item_types(self):
        """POST /item_types: controleert de velden, voegt het item type toe en slaat op."""
        item_types = data_provider.fetch_item_type_pool()
        item_type = self.read_json_body()
        if item_type is None:
            self.send_error_json(422, "De body moet geldige JSON zijn")
            return
        missing = item_types.get_missing_fields(item_type)
        if missing:
            self.send_error_json(422, f"Deze velden ontbreken: {', '.join(missing)}")
            return
        item_types.add_item_type(item_type)
        item_types.save()
        self.send_response(201)
        self.end_headers()

    def handle_post_item_lines(self):
        """POST /item_lines: controleer de velden, voeg de item line toe en sla op."""
        item_lines = data_provider.fetch_item_line_pool()
        item_line = self.read_json_body()
        if item_line is None:
            self.send_error_json(422, "De body moet geldige JSON zijn")
            return
        missing = [field for field in ("id", "name", "description") if field not in item_line]
        if missing:
            self.send_error_json(422, f"Deze velden ontbreken: {', '.join(missing)}")
            return
        item_lines.add_item_line(item_line)
        item_lines.save()
        self.send_response(201)
        self.end_headers()

    def handle_post_version_1(self, paths, user):
        if not auth_provider.has_access(user, paths, "post"):
            self.send_response(403)
            self.end_headers()
            return
        if paths[0] == "warehouses":
            self.handle_post_warehouses()
        elif paths[0] == "locations":
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            new_location = json.loads(post_data.decode())
            data_provider.fetch_location_pool().add_location(new_location)
            data_provider.fetch_location_pool().save()
            self.send_response(201)
            self.end_headers()
        elif paths[0] == "transfers":
            self.handle_post_transfers()
        elif paths[0] == "items":
            self.handle_post_items()
        elif paths[0] == "item_lines":
            self.handle_post_item_lines()
        elif paths[0] == "item_groups":
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            new_item_group = json.loads(post_data.decode())
            data_provider.fetch_item_group_pool().add_item_group(new_item_group)
            data_provider.fetch_item_group_pool().save()
            self.send_response(201)
            self.end_headers()
        elif paths[0] == "item_types":
            self.handle_post_item_types()
        elif paths[0] == "inventories":
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            new_inventory = json.loads(post_data.decode())
            data_provider.fetch_inventory_pool().add_inventory(new_inventory)
            data_provider.fetch_inventory_pool().save()
            self.send_response(201)
            self.end_headers()
        elif paths[0] == "suppliers":
            new_supplier = self.read_json_body()
            if new_supplier is None:
                self.send_error_json(422, "De body moet geldige JSON zijn")
                return
            suppliers = data_provider.fetch_supplier_pool()
            suppliers.add_supplier(new_supplier)
            suppliers.save()
            self.send_response(201)
            self.end_headers()
        elif paths[0] == "orders":
            self.handle_post_orders()
        elif paths[0] == "clients":
            #je kan nog een legen body sturen - bug
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            new_client = json.loads(post_data.decode())
            client_pool = Clients(SessionLocal())
            created_client = client_pool.add_client(new_client)
            self.send_response(201)
            self.send_header("Content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(created_client).encode("utf-8"))
        elif paths[0] == "shipments":
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            new_shipment = json.loads(post_data.decode())
            data_provider.fetch_shipment_pool().add_shipment(new_shipment)
            data_provider.fetch_shipment_pool().save()
            self.send_response(201)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.rate_limited():
            return
        api_key = self.headers.get("API_KEY")
        user = auth_provider.get_user(api_key)
        if user is None:
            self.send_response(401)
            self.end_headers()
        else:
            try:
                paths = self.path.split("/")
                if self.body_too_large():
                    return
                if len(paths) > 3 and paths[1] == "api" and paths[2] == "v1":
                    self.handle_post_version_1(paths[3:], user)
            except Exception:  # pylint: disable=broad-exception-caught  # any error -> 500
                self.send_response(500)
                self.end_headers()

    def handle_put_items(self, paths):
        """PUT /items/id: controleert id en velden, vervangt het item en slaat op."""
        if len(paths) != 2:
            self.send_error_json(404, "Dit pad bestaat niet")
            return
        items = data_provider.fetch_item_pool()
        existing = self.find_record(paths[1], items.get_item, "item")
        if existing is None:
            return
        item = self.read_json_body()
        if item is None:
            self.send_error_json(422, "De body moet geldige JSON zijn")
            return
        missing = items.get_missing_fields(item)
        if missing:
            self.send_error_json(422, f"Deze velden ontbreken: {', '.join(missing)}")
            return
        items.update_item(existing["id"], item)
        items.save()
        self.send_response(200)
        self.end_headers()

    def handle_put_item_types(self, paths):
        """PUT /item_types/id: controleert id en velden, vervangt het item type en slaat op."""
        if len(paths) != 2:
            self.send_error_json(404, "Dit pad bestaat niet")
            return
        item_types = data_provider.fetch_item_type_pool()
        existing = self.find_record(paths[1], item_types.get_item_type, "item type")
        if existing is None:
            return
        item_type = self.read_json_body()
        if item_type is None:
            self.send_error_json(422, "De body moet geldige JSON zijn")
            return
        missing = item_types.get_missing_fields(item_type)
        if missing:
            self.send_error_json(422, f"Deze velden ontbreken: {', '.join(missing)}")
            return
        item_types.update_item_type(existing["id"], item_type)
        item_types.save()
        self.send_response(200)
        self.end_headers()

    def handle_put_item_lines(self, paths):
        """PUT /item_lines/id: controleert id en velden, vervangt de item line en slaat op."""
        if len(paths) != 2:
            self.send_error_json(404, "Dit pad bestaat niet")
            return
        item_lines = data_provider.fetch_item_line_pool()
        existing = self.find_record(paths[1], item_lines.get_item_line, "item line")
        if existing is None:
            return
        item_line = self.read_json_body()
        if item_line is None:
            self.send_error_json(422, "De body moet geldige JSON zijn")
            return
        missing = [field for field in ("id", "name", "description") if field not in item_line]
        if missing:
            self.send_error_json(422, f"Deze velden ontbreken: {', '.join(missing)}")
            return
        item_lines.update_item_line(existing["id"], item_line)
        item_lines.save()
        self.send_response(200)
        self.end_headers()

    def handle_put_version_1(self, paths, user):
        if not auth_provider.has_access(user, paths, "put"):
            self.send_response(403)
            self.end_headers()
            return
        if paths[0] == "warehouses":
            self.handle_put_warehouses(paths)
        elif paths[0] == "locations":
            location_id = int(paths[1])
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            updated_location = json.loads(post_data.decode())
            data_provider.fetch_location_pool().update_location(location_id, updated_location)
            data_provider.fetch_location_pool().save()
            self.send_response(200)
            self.end_headers()
        elif paths[0] == "transfers":
            self.handle_put_transfers(paths)
        elif paths[0] == "items":
            self.handle_put_items(paths)
        elif paths[0] == "item_lines":
            self.handle_put_item_lines(paths)
        elif paths[0] == "item_groups":
            item_group_id = int(paths[1])
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            updated_item_group = json.loads(post_data.decode())
            data_provider.fetch_item_group_pool().update_item_group(item_group_id, updated_item_group)
            data_provider.fetch_item_group_pool().save()
            self.send_response(200)
            self.end_headers()
        elif paths[0] == "item_types":
            self.handle_put_item_types(paths)
        elif paths[0] == "inventories":
            # Inventory rows are keyed on a composite (item_id, location_id); a
            # single surrogate id is not meaningful in the new schema.
            self.send_response(404)
            self.end_headers()
        elif paths[0] == "suppliers":
            suppliers = data_provider.fetch_supplier_pool()
            supplier = self.find_record(paths[1], suppliers.get_supplier, "supplier")
            if supplier is None:
                return
            updated_supplier = self.read_json_body()
            if updated_supplier is None:
                self.send_error_json(422, "De body moet geldige JSON zijn")
                return
            suppliers.update_supplier(supplier["id"], updated_supplier)
            suppliers.save()
            self.send_response(200)
            self.end_headers()
        elif paths[0] == "orders":
            self.handle_put_orders(paths)
        elif paths[0] == "clients":
            try:
                client_id = int(paths[1])
                content_length = int(self.headers["Content-Length"])
                post_data = self.rfile.read(content_length)
                updated_client = json.loads(post_data.decode())

                client_pool = Clients(SessionLocal())
                client = client_pool.update_client(client_id, updated_client)

                if client is None:
                    self.send_response(404)
                    self.end_headers()
                    return

                self.send_response(200)
                self.end_headers()

            except Exception as error: # pylint: disable=broad-exception-caught
                traceback.print_exc(file=sys.stderr)
                body = json.dumps({"error": str(error)}).encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        elif paths[0] == "shipments":
            parts = len(paths)
            match parts:
                case 2:
                    shipment_id = int(paths[1])
                    content_length = int(self.headers["Content-Length"])
                    post_data = self.rfile.read(content_length)
                    updated_shipment = json.loads(post_data.decode())
                    data_provider.fetch_shipment_pool().update_shipment(shipment_id, updated_shipment)
                    data_provider.fetch_shipment_pool().save()
                    self.send_response(200)
                    self.end_headers()
                case 3:
                    if paths[2] == "orders":
                        shipment_id = int(paths[1])
                        content_length = int(self.headers["Content-Length"])
                        post_data = self.rfile.read(content_length)
                        updated_orders = json.loads(post_data.decode())
                        data_provider.fetch_shipment_pool().update_orders_in_shipment(shipment_id, updated_orders)
                        data_provider.fetch_shipment_pool().save()
                        self.send_response(200)
                        self.end_headers()
                    elif paths[2] == "items":
                        shipment_id = int(paths[1])
                        content_length = int(self.headers["Content-Length"])
                        post_data = self.rfile.read(content_length)
                        updated_items = json.loads(post_data.decode())
                        data_provider.fetch_shipment_pool().update_items_in_shipment(shipment_id, updated_items)
                        data_provider.fetch_shipment_pool().save()
                        self.send_response(200)
                        self.end_headers()
                    else:
                        self.send_response(404)
                        self.end_headers()
                case _:
                    self.send_response(404)
                    self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_PUT(self):
        if self.rate_limited():
            return
        api_key = self.headers.get("API_KEY")
        user = auth_provider.get_user(api_key)
        if user is None:
            self.send_response(401)
            self.end_headers()
        else:
            try:
                paths = self.path.split("/")
                if self.body_too_large():
                    return
                if len(paths) > 3 and paths[1] == "api" and paths[2] == "v1":
                    self.handle_put_version_1(paths[3:], user)
            except Exception:  # pylint: disable=broad-exception-caught  # any error -> 500
                self.send_response(500)
                self.end_headers()

    def handle_delete_items(self, paths):
        """DELETE /items/id: controleert het id, verwijdert het item en slaat op."""
        if len(paths) != 2:
            self.send_error_json(404, "Dit pad bestaat niet")
            return
        items = data_provider.fetch_item_pool()
        existing = self.find_record(paths[1], items.get_item, "item")
        if existing is None:
            return
        items.remove_item(existing["id"])
        items.save()
        self.send_response(200)
        self.end_headers()

    def handle_delete_item_types(self, paths):
        """DELETE /item_types/id: controleert het id, verwijdert het item type en slaat op."""
        if len(paths) != 2:
            self.send_error_json(404, "Dit pad bestaat niet")
            return
        item_types = data_provider.fetch_item_type_pool()
        existing = self.find_record(paths[1], item_types.get_item_type, "item type")
        if existing is None:
            return
        item_types.remove_item_type(existing["id"])
        item_types.save()
        self.send_response(200)
        self.end_headers()

    def handle_delete_item_lines(self, paths):
        """DELETE /item_lines/id: controleert het id, verwijdert de item line en slaat op."""
        if len(paths) != 2:
            self.send_error_json(404, "Dit pad bestaat niet")
            return
        item_lines = data_provider.fetch_item_line_pool()
        existing = self.find_record(paths[1], item_lines.get_item_line, "item line")
        if existing is None:
            return
        item_lines.remove_item_line(existing["id"])
        item_lines.save()
        self.send_response(200)
        self.end_headers()

    def handle_delete_version_1(self, paths, user):
        if not auth_provider.has_access(user, paths, "delete"):
            self.send_response(403)
            self.end_headers()
            return
        if paths[0] == "warehouses":
            self.handle_delete_warehouses(paths)
        elif paths[0] == "locations":
            location_id = int(paths[1])
            data_provider.fetch_location_pool().remove_location(location_id)
            data_provider.fetch_location_pool().save()
            self.send_response(200)
            self.end_headers()
        elif paths[0] == "transfers":
            self.handle_delete_transfers(paths)
        elif paths[0] == "items":
            self.handle_delete_items(paths)
        elif paths[0] == "item_lines":
            self.handle_delete_item_lines(paths)
        elif paths[0] == "item_groups":
            item_group_id = int(paths[1])
            data_provider.fetch_item_group_pool().remove_item_group(item_group_id)
            data_provider.fetch_item_group_pool().save()
            self.send_response(200)
            self.end_headers()
        elif paths[0] == "item_types":
            self.handle_delete_item_types(paths)
        elif paths[0] == "inventories":
            self.send_response(404)
            self.end_headers()
        elif paths[0] == "suppliers":
            suppliers = data_provider.fetch_supplier_pool()
            supplier = self.find_record(paths[1], suppliers.get_supplier, "supplier")
            if supplier is None:
                return
            suppliers.remove_supplier(supplier["id"])
            suppliers.save()
            self.send_response(200)
            self.end_headers()
        elif paths[0] == "orders":
            self.handle_delete_orders(paths)
        elif paths[0] == "clients":
            client_id = int(paths[1])

            client_pool = Clients(SessionLocal())
            client = client_pool.get_client(client_id)

            if client is None:
                self.send_response(404)
                self.end_headers()
                return

            client_pool.remove_client(client_id)

            self.send_response(200)
            self.end_headers()
        elif paths[0] == "shipments":
            shipment_id = int(paths[1])
            data_provider.fetch_shipment_pool().remove_shipment(shipment_id)
            data_provider.fetch_shipment_pool().save()
            self.send_response(200)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_DELETE(self):
        if self.rate_limited():
            return
        api_key = self.headers.get("API_KEY")
        user = auth_provider.get_user(api_key)
        if user is None:
            self.send_response(401)
            self.end_headers()
        else:
            try:
                paths = self.path.split("/")
                if len(paths) > 3 and paths[1] == "api" and paths[2] == "v1":
                    self.handle_delete_version_1(paths[3:], user)
            except Exception:  # pylint: disable=broad-exception-caught  # any error -> 500
                self.send_response(500)
                self.end_headers()

if __name__ == "__main__":
    PORT = 8000
    #single-threaded server
    with socketserver.TCPServer(("", PORT), ApiRequestHandler) as httpd:
        notification_processor.start()
        print(f"Serving on port {PORT}...")
        httpd.serve_forever()
