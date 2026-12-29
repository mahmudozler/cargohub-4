import os
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "v2", "api"))

from models.locations import Locations
from database.models import Base, Location

TEST_LOCATIONS = [
    {"id": 1, "warehouse_id": 10, "code": "A-01", "name": "Zone A Bin 1"},
    {"id": 2, "warehouse_id": 20, "code": "B-01", "name": "Zone B Bin 1"},
    {"id": 3, "warehouse_id": 10, "code": "A-02", "name": "Zone A Bin 2"},
]

NEW_LOCATION = {"id": 4, "warehouse_id": 30, "code": "C-01", "name": "Zone C Bin 1"}
UPDATED_LOCATION_2 = {"id": 2, "warehouse_id": 20, "code": "B-99", "name": "Zone B Bin 99"}


@pytest.fixture
def make_empty_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture
def make_session(make_empty_session):
    with make_empty_session() as db:
        db.add_all(Location(**location) for location in TEST_LOCATIONS)
        db.commit()
    return make_empty_session


@pytest.fixture
def locations(make_session):
    return Locations(make_session())


def same(location, expected):
    return all(location[key] == value for key, value in expected.items())


def test_get_locations_good(locations):
    result = locations.get_locations()
    assert [location["id"] for location in result] == [1, 2, 3]
    assert all(same(location, expected) for location, expected in zip(result, TEST_LOCATIONS))


def test_get_locations_bad_empty_table(make_empty_session):
    assert Locations(make_empty_session()).get_locations() == []


def test_get_location_good(locations):
    assert same(locations.get_location(2), TEST_LOCATIONS[1])


def test_get_location_bad_unknown_id(locations):
    assert locations.get_location(99) is None


def test_get_locations_in_warehouse_good(locations):
    result = locations.get_locations_in_warehouse(10)

    assert result == [TEST_LOCATIONS[0], TEST_LOCATIONS[2]]


def test_get_locations_in_warehouse_one_location(locations):
    result = locations.get_locations_in_warehouse(20)

    assert result == [TEST_LOCATIONS[1]]


def test_get_locations_in_warehouse_bad_unknown_id(locations):
    result = locations.get_locations_in_warehouse(999)

    assert result == []


def test_add_location_good(locations):
    new_location = {"id": 4, "warehouse_id": 30, "code": "C-01"}

    locations.add_location(new_location)

    result = locations.get_location(4)
    assert result["warehouse_id"] == 30
    assert result["code"] == "C-01"
    assert len(locations.get_locations()) == 4


def test_add_location_sets_timestamps(locations):
    new_location = {"id": 4, "warehouse_id": 30, "code": "C-01"}

    before = datetime.now(timezone.utc).replace(tzinfo=None)
    locations.add_location(new_location)
    after = datetime.now(timezone.utc).replace(tzinfo=None)

    result = locations.get_location(4)
    assert result["created_at"].endswith("Z")
    assert result["updated_at"].endswith("Z")

    created_at = datetime.fromisoformat(result["created_at"][:-1])
    updated_at = datetime.fromisoformat(result["updated_at"][:-1])
    assert before <= created_at <= updated_at <= after


def test_add_location_empty(empty_locations):
    new_location = {"id": 1, "warehouse_id": 10, "code": "A-01"}

    empty_locations.add_location(new_location)

    assert len(empty_locations.get_locations()) == 1
    assert empty_locations.get_location(1)["code"] == "A-01"


def test_add_location_save_persists(locations, tmp_path):
    new_location = {"id": 4, "warehouse_id": 30, "code": "C-01"}

    locations.add_location(new_location)
    locations.save()

    reloaded = Locations(str(tmp_path) + os.sep)
    assert reloaded.get_location(4)["code"] == "C-01"


def test_update_location_good(locations):
    updated = {"id": 2, "warehouse_id": 20, "code": "B-99"}

    locations.update_location(2, updated)

    result = locations.get_location(2)
    assert result["code"] == "B-99"
    assert "updated_at" in result
    assert len(locations.get_locations()) == 3


def test_update_location_other_locations_unchanged(locations):
    updated = {"id": 2, "warehouse_id": 20, "code": "B-99"}

    locations.update_location(2, updated)

    assert locations.get_location(1) == TEST_LOCATIONS[0]
    assert locations.get_location(3) == TEST_LOCATIONS[2]


def test_update_location_bad_unknown_id(locations):
    updated = {"id": 999, "warehouse_id": 20, "code": "X-01"}

    locations.update_location(999, updated)

    assert locations.get_location(999) is None
    assert locations.get_locations() == TEST_LOCATIONS


def test_update_location_empty(empty_locations):
    updated = {"id": 1, "warehouse_id": 10, "code": "A-01"}

    empty_locations.update_location(1, updated)

    assert empty_locations.get_locations() == []


def test_update_location_save_persists(locations, tmp_path):
    updated = {"id": 2, "warehouse_id": 20, "code": "B-99"}

    locations.update_location(2, updated)
    locations.save()

    reloaded = Locations(str(tmp_path) + os.sep)
    assert reloaded.get_location(2)["code"] == "B-99"


def test_remove_location_good(locations):
    locations.remove_location(2)

    assert locations.get_location(2) is None
    assert locations.get_locations() == [TEST_LOCATIONS[0], TEST_LOCATIONS[2]]


def test_remove_location_bad_unknown_id(locations):
    locations.remove_location(999)

    assert locations.get_locations() == TEST_LOCATIONS


def test_remove_location_empty(empty_locations):
    empty_locations.remove_location(1)

    assert empty_locations.get_locations() == []


def test_remove_location_save_persists(locations, tmp_path):
    locations.remove_location(2)
    locations.save()

    reloaded = Locations(str(tmp_path) + os.sep)
    assert reloaded.get_location(2) is None
    assert len(reloaded.get_locations()) == 2
