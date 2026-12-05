import json

from models.base import Base
from providers import data_provider

TRANSFERS = []

class Transfers(Base):
    def __init__(self, root_path, is_debug=False):
        self.data_path = root_path + "transfer.json"
        self.load(is_debug)

    def get_transfers(self):
        if not self.data:
            return []

        items_per_transfer = {}
        for row in data_provider.fetch_transfer_item_pool().data:
            items_per_transfer.setdefault(row["transfer_id"], []).append(
                {"item_id": row["item_id"], "amount": row["amount"]}
            )

        result = []
        for transfer in self.data:
            transfer = dict(transfer)
            transfer["items"] = items_per_transfer.get(transfer["id"], [])
            result.append(transfer)
        return result

    def get_transfer(self, transfer_id):
        for transfer in self.data:
            if transfer["id"] == transfer_id:
                return self._with_items(transfer)
        return None

    def get_items_in_transfer(self, transfer_id):
        rows = data_provider.fetch_transfer_item_pool().get_items_for_transfer(transfer_id)
        return [{"item_id": row["item_id"], "amount": row["amount"]} for row in rows]

    def add_transfer(self, transfer):
        items = transfer.pop("items", [])
        transfer["transfer_status"] = "Scheduled"
        transfer["created_at"] = self.get_timestamp()
        transfer["updated_at"] = self.get_timestamp()
        self.data.append(transfer)
        self._save_items_for_transfer(transfer["id"], items)

    def update_transfer(self, transfer_id, transfer):
        index = self._index_of(transfer_id)
        if index is None:
            return
        items = transfer.pop("items", None)
        transfer["updated_at"] = self.get_timestamp()
        self.data[index] = transfer
        if items is not None:
            self._save_items_for_transfer(transfer_id, items)

    def commit_transfer(self, transfer_id):
        """Move the items of a transfer between its locations and mark it as processed.

        Returns False if the transfer does not exist."""
        index = self._index_of(transfer_id)
        if index is None:
            return False
        transfer = self.data[index]

        inventory_pool = data_provider.fetch_inventory_pool()
        for row in self.get_items_in_transfer(transfer_id):
            self._move_item(
                inventory_pool, row["item_id"], row["amount"],
                transfer["from_location_id"], transfer["to_location_id"],
            )
        inventory_pool.save()

        transfer["transfer_status"] = "Processed"
        transfer["updated_at"] = self.get_timestamp()
        return True

    @staticmethod
    def _move_item(inventory_pool, item_id, amount, from_location_id, to_location_id):
        source = inventory_pool.get_inventory(item_id, from_location_id)
        if source is not None:
            source["quantity_on_hand"] -= amount
            inventory_pool.update_inventory(item_id, from_location_id, source)

        destination = inventory_pool.get_inventory(item_id, to_location_id)
        if destination is not None:
            destination["quantity_on_hand"] += amount
            inventory_pool.update_inventory(item_id, to_location_id, destination)
        else:
            inventory_pool.add_inventory({
                "item_id": item_id,
                "location_id": to_location_id,
                "quantity_on_hand": amount,
                "quantity_expected": 0,
                "quantity_ordered": 0,
                "quantity_allocated": 0,
            })

    def remove_transfer(self, transfer_id):
        index = self._index_of(transfer_id)
        if index is None:
            return
        del self.data[index]
        transfer_item_pool = data_provider.fetch_transfer_item_pool()
        transfer_item_pool.remove_items_for_transfer(transfer_id)
        transfer_item_pool.save()

    def _index_of(self, transfer_id):
        for index, transfer in enumerate(self.data):
            if transfer["id"] == transfer_id:
                return index
        return None

    @staticmethod
    def _save_items_for_transfer(transfer_id, items):
        transfer_item_pool = data_provider.fetch_transfer_item_pool()
        transfer_item_pool.set_items_for_transfer(transfer_id, items)
        transfer_item_pool.save()

    def _with_items(self, transfer):
        transfer = dict(transfer)
        transfer["items"] = self.get_items_in_transfer(transfer["id"])
        return transfer

    def load(self, is_debug):
        if is_debug:
            self.data = TRANSFERS
        else:
            with open(self.data_path, "r", encoding="utf-8") as f:
                self.data = json.load(f)

    def save(self):
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
