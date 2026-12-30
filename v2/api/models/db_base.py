from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy.orm import Session


class DbBase:
    def __init__(self, db: Session):
        self.db = db

    @contextmanager
    def open_session(self):
        try:
            yield self.db
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.close()

    def save_row(self, row):
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self.to_dict(row)

    @staticmethod
    def to_dict(row):
        result = {}
        for column in row.__table__.columns:
            value = getattr(row, column.name)
            if isinstance(value, datetime):
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                value = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result[column.name] = value
        return result

    @staticmethod
    def now():
        return datetime.now(timezone.utc)

    def save(self):
        pass
