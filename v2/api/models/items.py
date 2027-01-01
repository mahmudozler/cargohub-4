from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Item

# Velden die een item minimaal moet hebben bij POST en PUT.
REQUIRED_FIELDS = [
    "id", "code", "description", "item_line_id",
    "item_group_id", "item_type_id", "supplier_id",
]

# Deze velden zet de server zelf, de client kan ze niet veranderen.
SERVER_FIELDS = {"id", "created_at", "updated_at"}


class Items:
    """Alle items uit de tabel item."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def to_dict(item):
        """Zet een Item rij om naar een dict in hetzelfde formaat als de oude json."""
        result = {}
        for column in Item.__table__.columns:
            value = getattr(item, column.name)
            if isinstance(value, datetime):
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                value = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            elif isinstance(value, Decimal):
                value = float(value)
            result[column.name] = value
        return result

    @staticmethod
    def now():
        """Het huidige tijdstip in utc."""
        return datetime.now(timezone.utc)

    def get_items(self):
        """Geeft de lijst met alle items gesorteerd op id."""
        try:
            rows = self.db.scalars(select(Item).order_by(Item.id)).all()
            return [self.to_dict(row) for row in rows]
        finally:
            self.db.close()

    def get_item(self, item_id):
        """Geeft het item met dit id of None als het niet bestaat."""
        try:
            row = self.db.get(Item, item_id)
            return self.to_dict(row) if row is not None else None
        finally:
            self.db.close()

    def get_item_ids_where(self, column, value):
        """Geeft de id's van alle items waarbij colum gelijk is aan value."""
        try:
            query = select(Item.id).where(column == value).order_by(Item.id)
            return list(self.db.scalars(query).all())
        finally:
            self.db.close()

    def get_items_for_item_line(self, item_line_id):
        """Geeft de id's van alle items in deze item line."""
        return self.get_item_ids_where(Item.item_line_id, item_line_id)

    def get_items_for_item_group(self, item_group_id):
        """Geeft de id's van alle items in deze item group."""
        return self.get_item_ids_where(Item.item_group_id, item_group_id)

    def get_items_for_item_type(self, item_type_id):
        """Geeft de id's van alle items van dit item type."""
        return self.get_item_ids_where(Item.item_type_id, item_type_id)

    def get_items_for_supplier(self, supplier_id):
        """Geeft de volledige items van deze leverancier."""
        try:
            query = select(Item).where(Item.supplier_id == supplier_id).order_by(Item.id)
            return [self.to_dict(row) for row in self.db.scalars(query).all()]
        finally:
            self.db.close()

    def get_missing_fields(self, item):
        """Geeft de verplichte velden die in dit item ontbreken."""
        return [field for field in REQUIRED_FIELDS if field not in item]

    def add_item(self, item):
        """Voegt een item toe aan de tabel en zet created_at en updated_at."""
        try:
            values = {
                column.name: item[column.name]
                for column in Item.__table__.columns
                if column.name in item and column.name not in {"created_at", "updated_at"}
            }
            row = Item(**values, created_at=self.now(), updated_at=self.now())
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
            return self.to_dict(row)
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def update_item(self, item_id, item):
        """Wijzigt het item met dit id en zet updated_at."""
        try:
            row = self.db.get(Item, item_id)
            if row is None:
                return None
            for column in Item.__table__.columns:
                if column.name in item and column.name not in SERVER_FIELDS:
                    setattr(row, column.name, item[column.name])
            row.updated_at = self.now()
            self.db.commit()
            self.db.refresh(row)
            return self.to_dict(row)
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def remove_item(self, item_id):
        """Verwijdert het item met dit id uit de tabel."""
        try:
            row = self.db.get(Item, item_id)
            if row is not None:
                self.db.delete(row)
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def save(self):
        """Niet meer nodig, ik hou m ff zo anders krijg ik een error(later fixen)"""
