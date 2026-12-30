from sqlalchemy import select

from models.db_base import DbBase
from database.models import Warehouse

SERVER_FIELDS = {"id", "created_at", "updated_at"}


class Warehouses(DbBase):
    def get_warehouses(self):
        with self.open_session():
            rows = self.db.scalars(select(Warehouse).order_by(Warehouse.id)).all()
            return [self.to_dict(row) for row in rows]

    def get_warehouse(self, warehouse_id):
        with self.open_session():
            row = self.db.get(Warehouse, warehouse_id)
            return self.to_dict(row) if row is not None else None

    def add_warehouse(self, warehouse):
        with self.open_session():
            values = {
                column.name: warehouse[column.name]
                for column in Warehouse.__table__.columns
                if column.name in warehouse and column.name not in {"created_at", "updated_at"}
            }
            now = self.now()
            row = Warehouse(**values, created_at=now, updated_at=now)
            return self.save_row(row)

    def update_warehouse(self, warehouse_id, warehouse):
        with self.open_session():
            row = self.db.get(Warehouse, warehouse_id)
            if row is None:
                return None
            for column in Warehouse.__table__.columns:
                if column.name in warehouse and column.name not in SERVER_FIELDS:
                    setattr(row, column.name, warehouse[column.name])
            row.updated_at = self.now()
            return self.save_row(row)

    def remove_warehouse(self, warehouse_id):
        with self.open_session():
            row = self.db.get(Warehouse, warehouse_id)
            if row is not None:
                self.db.delete(row)
                self.db.commit()
