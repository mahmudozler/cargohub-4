import json

from models.base import Base

WAREHOUSES = []

class Warehouses(Base):
    def __init__(self, root_path, is_debug=False):
        self.data_path = root_path + "warehouse.json"
        self.load(is_debug)

    def get_warehouses(self):
        return self.data

    def get_warehouse(self, warehouse_id):
        for warehouse in self.data:
            if warehouse["id"] == warehouse_id:
                return warehouse
        return None

    def add_warehouse(self, warehouse):
        warehouse["created_at"] = self.get_timestamp()
        warehouse["updated_at"] = self.get_timestamp()
        self.data.append(warehouse)

    def update_warehouse(self, warehouse_id, warehouse):
        index = self._index_of(warehouse_id)
        if index is None:
            return
        warehouse["updated_at"] = self.get_timestamp()
        self.data[index] = warehouse

    def remove_warehouse(self, warehouse_id):
        index = self._index_of(warehouse_id)
        if index is None:
            return
        del self.data[index]

    def _index_of(self, warehouse_id):
        for index, warehouse in enumerate(self.data):
            if warehouse["id"] == warehouse_id:
                return index
        return None

    def load(self, is_debug):
        if is_debug:
            self.data = WAREHOUSES
        else:
            with open(self.data_path, "r", encoding="utf-8") as f:
                self.data = json.load(f)

    def save(self):
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
