from sqlalchemy import select

from models.db_base import DbBase
from database.models import Location

SERVER_FIELDS = {"id", "created_at", "updated_at"}


class Locations(DbBase):
    def get_locations(self):
        with self.open_session():
            rows = self.db.scalars(select(Location).order_by(Location.id)).all()
            return [self.to_dict(row) for row in rows]

    def get_location(self, location_id):
        with self.open_session():
            row = self.db.get(Location, location_id)
            return self.to_dict(row) if row is not None else None

    def get_locations_in_warehouse(self, warehouse_id):
        with self.open_session():
            query = select(Location).where(Location.warehouse_id == warehouse_id).order_by(Location.id)
            return [self.to_dict(row) for row in self.db.scalars(query).all()]

    def add_location(self, location):
        with self.open_session():
            values = {
                column.name: location[column.name]
                for column in Location.__table__.columns
                if column.name in location and column.name not in {"created_at", "updated_at"}
            }
            now = self.now()
            row = Location(**values, created_at=now, updated_at=now)
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
            return self.to_dict(row)

    def update_location(self, location_id, location):
        with self.open_session():
            row = self.db.get(Location, location_id)
            if row is None:
                return None
            for column in Location.__table__.columns:
                if column.name in location and column.name not in SERVER_FIELDS:
                    setattr(row, column.name, location[column.name])
            row.updated_at = self.now()
            self.db.commit()
            self.db.refresh(row)
            return self.to_dict(row)

    def remove_location(self, location_id):
        with self.open_session():
            row = self.db.get(Location, location_id)
            if row is not None:
                self.db.delete(row)
                self.db.commit()
