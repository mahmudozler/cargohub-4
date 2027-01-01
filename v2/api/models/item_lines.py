from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import ItemLine

# Velden die een item line minimaal moet hebben bij POST en PUT.
REQUIRED_FIELDS = ["id", "name", "description"]

# Deze velden zet de server zelf, de client kan ze niet veranderen.
SERVER_FIELDS = {"id", "created_at", "updated_at"}


class ItemLines:

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def to_dict(item_line):
        """Zet een ItemLine rij om naar een dict in hetzelfde formaat als de oude json."""
        result = {}
        for column in ItemLine.__table__.columns:
            value = getattr(item_line, column.name)
            if isinstance(value, datetime):
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                value = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result[column.name] = value
        return result

    @staticmethod
    def now():
        """Het huidige tijdstip in utc."""
        return datetime.now(timezone.utc)

    def get_item_lines(self):
        """Geeft de lijst met alle item lines gesorteerd op id."""
        try:
            rows = self.db.scalars(select(ItemLine).order_by(ItemLine.id)).all()
            return [self.to_dict(row) for row in rows]
        finally:
            self.db.close()

    def get_item_line(self, item_line_id):
        """Geeft de item line met dit id, of None als die niet bestaat."""
        try:
            row = self.db.get(ItemLine, item_line_id)
            return self.to_dict(row) if row is not None else None
        finally:
            self.db.close()

    def get_missing_fields(self, item_line):
        """Geeft de verplichte velden die ontbreken in item_line."""
        return [field for field in REQUIRED_FIELDS if field not in item_line]

    def add_item_line(self, item_line):
        """Voegt een item line toe aan de tabel en zet created_at en updated_at."""
        try:
            values = {
                column.name: item_line[column.name]
                for column in ItemLine.__table__.columns
                if column.name in item_line and column.name not in {"created_at", "updated_at"}
            }
            row = ItemLine(**values, created_at=self.now(), updated_at=self.now())
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
            return self.to_dict(row)
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def update_item_line(self, item_line_id, item_line):
        """Wijzigt de item line met dit id en zet updated_at. Geeft None als die niet bestaat."""
        try:
            row = self.db.get(ItemLine, item_line_id)
            if row is None:
                return None
            for column in ItemLine.__table__.columns:
                if column.name in item_line and column.name not in SERVER_FIELDS:
                    setattr(row, column.name, item_line[column.name])
            row.updated_at = self.now()
            self.db.commit()
            self.db.refresh(row)
            return self.to_dict(row)
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def remove_item_line(self, item_line_id):
        """Verwijdert de item line met dit id uit de tabel."""
        try:
            row = self.db.get(ItemLine, item_line_id)
            if row is not None:
                self.db.delete(row)
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def save(self):
        """Laat ik nog ff staan"""
