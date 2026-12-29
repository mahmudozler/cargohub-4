from datetime import datetime, timezone

from sqlalchemy import DateTime, delete, func, or_, select
from sqlalchemy.orm import Session

from providers import data_provider
from database.models import Order, OrderItem

SERVER_FIELDS = {"id", "created_at", "updated_at"}


class Orders:
    def __init__(self, db: Session):
        self.db = db

    def get_orders(self):
        try:
            return self.get_orders_with_items(select(Order))
        finally:
            self.db.close()

    def get_order(self, order_id):
        try:
            orders = self.get_orders_with_items(select(Order).where(Order.id == order_id))
            return orders[0] if orders else None
        finally:
            self.db.close()

    def get_items_in_order(self, order_id):
        try:
            return self.get_items_per_order([order_id]).get(order_id, [])
        finally:
            self.db.close()

    def get_orders_for_client(self, client_id):
        try:
            return self.get_orders_with_items(select(Order).where(or_(
                Order.client_id == client_id,
                Order.ship_to_client_id == client_id,
                Order.bill_to_client_id == client_id,
            )))
        finally:
            self.db.close()

    def add_order(self, order):
        try:
            values = self.get_column_values(order, {"created_at", "updated_at"})
            now = self.now()
            row = Order(**values, created_at=now, updated_at=now)
            self.db.add(row)
            self.db.flush()
            self.replace_order_items(row.id, order.get("items", []))
            self.db.commit()
            return self.get_orders_with_items(select(Order).where(Order.id == row.id))[0]
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def update_order(self, order_id, order):
        return self.save_order_changes(order_id, self.get_column_values(order, SERVER_FIELDS), order.get("items"))

    def update_items_in_order(self, order_id, items):
        return self.save_order_changes(order_id, {}, items)

    def remove_order(self, order_id):
        try:
            row = self.db.get(Order, order_id)
            if row is not None:
                self.db.execute(delete(OrderItem).where(OrderItem.order_id == order_id))
                self.db.delete(row)
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def save(self):
        pass

    @staticmethod
    def now():
        return datetime.now(timezone.utc)

    def save_order_changes(self, order_id, values, items):
        try:
            row = self.db.get(Order, order_id)
            if row is None:
                return None
            for name, value in values.items():
                setattr(row, name, value)
            row.updated_at = self.now()

            old_items = []
            if items is not None:
                old_items = self.get_items_per_order([order_id]).get(order_id, [])
                self.replace_order_items(order_id, items)
            self.db.commit()

            if items is not None:
                self.update_allocated_quantities(old_items, items)
            return self.get_orders_with_items(select(Order).where(Order.id == order_id))[0]
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def replace_order_items(self, order_id, items):
        self.db.execute(delete(OrderItem).where(OrderItem.order_id == order_id))
        last_id = self.db.scalar(select(func.max(OrderItem.id))) or 0
        for order_item_id, item in enumerate(items, start=last_id + 1):
            self.db.add(OrderItem(
                id=order_item_id,
                order_id=order_id,
                item_id=item["item_id"],
                amount=item["amount"],
                unit_price=item.get("unit_price"),
            ))

    def get_items_per_order(self, order_ids=None):
        query = select(OrderItem).order_by(OrderItem.id)
        if order_ids is not None:
            query = query.where(OrderItem.order_id.in_(order_ids))
        result = {}
        for row in self.db.scalars(query):
            result.setdefault(row.order_id, []).append({"item_id": row.item_id, "amount": row.amount})
        return result

    def get_orders_with_items(self, query):
        rows = self.db.scalars(query.order_by(Order.id)).all()
        order_ids = None if query.whereclause is None else [row.id for row in rows]
        items = self.get_items_per_order(order_ids)
        return [{**self.to_dict(row), "items": items.get(row.id, [])} for row in rows]

    @staticmethod
    def to_dict(order):
        result = {}
        for column in Order.__table__.columns:
            value = getattr(order, column.name)
            if isinstance(value, datetime):
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                value = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result[column.name] = value
        return result

    @staticmethod
    def get_column_values(order, skipped_fields):
        result = {}
        for column in Order.__table__.columns:
            if column.name not in order or column.name in skipped_fields:
                continue
            value = order[column.name]
            if isinstance(column.type, DateTime) and isinstance(value, str):
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
            result[column.name] = value
        return result

    @staticmethod
    def update_allocated_quantities(old_items, new_items):
        old_amounts = {item["item_id"]: item["amount"] for item in old_items}
        new_amounts = {item["item_id"]: item["amount"] for item in new_items}

        inventory_pool = data_provider.fetch_inventory_pool()
        for item_id in old_amounts | new_amounts:
            difference = new_amounts.get(item_id, 0) - old_amounts.get(item_id, 0)
            inventories = inventory_pool.get_inventories_for_item(item_id)
            if difference == 0 or not inventories:
                continue
            largest_inventory = max(inventories, key=lambda x: x["quantity_on_hand"])
            largest_inventory["quantity_allocated"] = max(0, largest_inventory["quantity_allocated"] + difference)
            inventory_pool.update_inventory(item_id, largest_inventory["location_id"], largest_inventory)
        inventory_pool.save()
