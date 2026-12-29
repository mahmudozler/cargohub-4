from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Location

SERVER_FIELDS = {"id", "created_at", "updated_at"}


class Locations:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def to_dict(location):
        result = {}
        for column in Location.__table__.columns:
            value = getattr(location, column.name)
            if isinstance(value, datetime):
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                value = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result[column.name] = value
        return result

    @staticmethod
    def now():
        return datetime.now(timezone.utc)

    def get_locations(self):
        try:
            rows = self.db.scalars(select(Location).order_by(Location.id)).all()
            return [self.to_dict(row) for row in rows]
        finally:
            self.db.close()

    def get_location(self, location_id):
        try:
            row = self.db.get(Location, location_id)
            return self.to_dict(row) if row is not None else None
        finally:
            self.db.close()

    def get_locations_in_warehouse(self, warehouse_id):
        try:
            query = select(Location).where(Location.warehouse_id == warehouse_id).order_by(Location.id)
            return [self.to_dict(row) for row in self.db.scalars(query).all()]
        finally:
            self.db.close()

    def add_location(self, location):
        try:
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
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def update_location(self, location_id, location):
        try:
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
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def remove_location(self, location_id):
        try:
            row = self.db.get(Location, location_id)
            if row is not None:
                self.db.delete(row)
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def save(self):
        pass
