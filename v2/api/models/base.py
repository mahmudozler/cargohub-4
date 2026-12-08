import json
from datetime import datetime

class Base:
    data = []
    data_path = ""

    def get_timestamp(self):
        return datetime.utcnow().isoformat() + "Z"

    def load_json(self, is_debug, debug_data):
        if is_debug:
            self.data = debug_data
        else:
            with open(self.data_path, "r", encoding="utf-8") as f:
                self.data = json.load(f)

    def save(self):
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
