import json

from models.base import Base

ITEM_TYPES = []

# Velden die een item type minimaal moet hebben bij POST en PUT.
REQUIRED_FIELDS = ["id", "name", "description"]


class ItemTypes(Base):
    """Alle item types uit data/item_type.json."""

    def __init__(self, root_path, is_debug=False):
        self.data_path = root_path + "item_type.json"
        self.data = []
        self.load(is_debug)

    def get_item_types(self):
        """Geef de lijst met alle item types."""
        return self.data

    def get_item_type(self, item_type_id):
        """Geef het item type met dit id, of None als het niet bestaat."""
        for item_type in self.data:
            if item_type["id"] == item_type_id:
                return item_type
        return None

    def get_missing_fields(self, item_type):
        """Geeft de verplichte velden die ontbreken in het item type."""
        return [field for field in REQUIRED_FIELDS if field not in item_type]

    def add_item_type(self, item_type):
        """Voegt een item type toe met created_at en updated_at."""
        item_type["created_at"] = self.get_timestamp()
        item_type["updated_at"] = self.get_timestamp()
        self.data.append(item_type)

    def update_item_type(self, item_type_id, item_type):
        """Vervangt het item type met dit id"""
        item_type["updated_at"] = self.get_timestamp()
        for i, existing in enumerate(self.data):
            if existing["id"] == item_type_id:
                self.data[i] = item_type
                break

    def remove_item_type(self, item_type_id):
        """Verwijdert het item type met dit id."""
        self.data = [item_type for item_type in self.data if item_type["id"] != item_type_id]

    def load(self, is_debug):
        """Leest item_type.json in."""
        if is_debug:
            self.data = ITEM_TYPES
        else:
            with open(self.data_path, "r", encoding="utf-8") as f:
                self.data = json.load(f)

    def save(self):
        """Schrijft alle item types terug naar item_type.json."""
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
