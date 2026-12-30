from sqlalchemy import delete, func, select

from providers import data_provider
from models.db_base import DbBase
from database.models import Transfer, TransferItem

SERVER_FIELDS = {"id", "created_at", "updated_at"}


class Transfers(DbBase):
    def get_transfers(self):
        with self.open_session():
            rows = self.db.scalars(select(Transfer).order_by(Transfer.id)).all()
            items = self.get_items_per_transfer(select(TransferItem))
            return [{**self.to_dict(row), "items": items.get(row.id, [])} for row in rows]

    def get_transfer(self, transfer_id):
        with self.open_session():
            row = self.db.get(Transfer, transfer_id)
            return self.get_transfer_with_items(row) if row is not None else None

    def get_items_in_transfer(self, transfer_id):
        with self.open_session():
            return self.get_transfer_items(transfer_id)

    def add_transfer(self, transfer):
        with self.open_session():
            values = {
                column.name: transfer[column.name]
                for column in Transfer.__table__.columns
                if column.name in transfer and column.name not in {"transfer_status", "created_at", "updated_at"}
            }
            now = self.now()
            row = Transfer(**values, transfer_status="Scheduled", created_at=now, updated_at=now)
            self.db.add(row)
            self.db.flush()
            self.replace_transfer_items(row.id, transfer.get("items", []))
            self.db.commit()
            return self.get_transfer_with_items(row)

    def update_transfer(self, transfer_id, transfer):
        with self.open_session():
            row = self.db.get(Transfer, transfer_id)
            if row is None:
                return None
            for column in Transfer.__table__.columns:
                if column.name in transfer and column.name not in SERVER_FIELDS:
                    setattr(row, column.name, transfer[column.name])
            row.updated_at = self.now()
            if transfer.get("items") is not None:
                self.replace_transfer_items(transfer_id, transfer["items"])
            self.db.commit()
            return self.get_transfer_with_items(row)

    def commit_transfer(self, transfer_id):
        with self.open_session():
            row = self.db.get(Transfer, transfer_id)
            if row is None:
                return False
            row.transfer_status = "Processed"
            row.updated_at = self.now()
            self.db.flush()

            inventory_pool = data_provider.fetch_inventory_pool()
            for item in self.get_transfer_items(transfer_id):
                self.move_item(
                    inventory_pool, item["item_id"], item["amount"],
                    row.from_location_id, row.to_location_id,
                )
            inventory_pool.save()
            self.db.commit()
            return True

    def remove_transfer(self, transfer_id):
        with self.open_session():
            row = self.db.get(Transfer, transfer_id)
            if row is not None:
                self.db.execute(delete(TransferItem).where(TransferItem.transfer_id == transfer_id))
                self.db.delete(row)
                self.db.commit()

    def get_transfer_with_items(self, transfer):
        return {**self.to_dict(transfer), "items": self.get_transfer_items(transfer.id)}

    def get_transfer_items(self, transfer_id):
        query = select(TransferItem).where(TransferItem.transfer_id == transfer_id)
        return self.get_items_per_transfer(query).get(transfer_id, [])

    def get_items_per_transfer(self, query):
        result = {}
        for row in self.db.scalars(query.order_by(TransferItem.id)):
            result.setdefault(row.transfer_id, []).append({"item_id": row.item_id, "amount": row.amount})
        return result

    def replace_transfer_items(self, transfer_id, items):
        self.db.execute(delete(TransferItem).where(TransferItem.transfer_id == transfer_id))
        last_id = self.db.scalar(select(func.max(TransferItem.id))) or 0
        for transfer_item_id, item in enumerate(items, start=last_id + 1):
            self.db.add(TransferItem(
                id=transfer_item_id,
                transfer_id=transfer_id,
                item_id=item["item_id"],
                amount=item["amount"],
            ))

    @staticmethod
    def move_item(inventory_pool, item_id, amount, from_location_id, to_location_id):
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
