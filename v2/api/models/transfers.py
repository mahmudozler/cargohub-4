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
        data_provider.fetch_transfer_item_pool().set_items_for_transfer(transfer["id"], items)

    def update_transfer(self, transfer_id, transfer):
        items = transfer.pop("items", None)
        transfer["updated_at"] = self.get_timestamp()
        for i, existing in enumerate(self.data):
            if existing["id"] == transfer_id:
                self.data[i] = transfer
                break
        if items is not None:
            data_provider.fetch_transfer_item_pool().set_items_for_transfer(transfer_id, items)

    def remove_transfer(self, transfer_id):
        for x in self.data:
            if x["id"] == transfer_id:
                self.data.remove(x)
                break
        data_provider.fetch_transfer_item_pool().remove_items_for_transfer(transfer_id)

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
