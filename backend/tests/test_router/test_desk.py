from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.auth_utils import get_current_user
from app.dependencies import get_db
from app.models import DayCompletion, HabitLog, PlayerXPEvent, User
from app.routers import desk_router
from app.utils import time


@pytest.fixture
def desk(db, monkeypatch):
    state = {"day": date(2026, 12, 18), "user": 1}
    monkeypatch.setattr(time, "get_user_date", lambda tz: state["day"])
    db.add_all([User(id=i, username=f"user{i}", timezone="America/New_York") for i in (1, 2)])
    db.commit()
    app = FastAPI()
    app.include_router(desk_router.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(User, state["user"])
    with TestClient(app) as client:
        yield client, state


def create(desk, **item):
    client, state = desk
    return client.post("/desk", json={"day": str(state["day"]), "item": item})


def change(desk, row, **change):
    client, state = desk
    return client.patch(f"/desk/{row['id']}", json={
        "day": str(state["day"]), "revision": row["revision"], **change,
    })


def test_one_off_persists_once_until_completed_and_undo_is_same_day(desk, db):
    client, state = desk
    row = create(desk, kind="task", name="  Haircut  ", start_date="2026-12-19", time="14:30").json()
    assert row["name"] == "Haircut"
    assert change(desk, row, count=1).status_code == 422
    state["day"] += timedelta(days=5)
    assert client.get("/desk").json()["items"] == [row]
    done = change(desk, row, count=1).json()
    assert done["count"] == 1
    undone = change(desk, done, count=0).json()
    done = change(desk, undone, count=1).json()
    state["day"] += timedelta(days=1)
    assert client.get("/desk").json()["items"] == []
    assert change(desk, done, count=0).status_code == 409
    assert not any(db.query(model).count() for model in (HabitLog, DayCompletion, PlayerXPEvent))
    assert db.get(User, 1).player_xp == 0


def test_recurring_checks_and_water_reset_without_changing_tasks(desk):
    client, state = desk
    check = create(desk, kind="reminder", weekdays=[4, 2, 0], name="Exfoliate").json()
    water = create(desk, kind="water", goal=2).json()
    assert create(desk, kind="water", goal=8).status_code == 409
    assert change(desk, water, count=3).status_code == 422
    water = change(desk, water, count=2).json()
    water = change(desk, water, item={"kind": "water", "goal": 1}).json()
    assert water["count"] == 1
    check = change(desk, check, count=1).json()
    state["day"] += timedelta(days=1)
    assert [i["count"] for i in client.get("/desk").json()["items"]] == [0, 0]
    assert change(desk, check, count=1).status_code == 422
    assert client.patch(f"/desk/{water['id']}", json={
        "day": "2026-12-18", "revision": water["revision"], "count": 1,
    }).status_code == 409


def test_changes_require_owner_and_matching_revision(desk):
    client, state = desk
    old = create(desk, kind="task", name="Call", start_date="2026-12-18").json()
    url = f"/desk/{old['id']}"
    params = {"day": str(state["day"]), "revision": old["revision"]}
    state["user"] = 2
    assert client.get("/desk").json()["items"] == []
    assert change(desk, old, count=1).status_code == 404
    assert client.delete(url, params=params).status_code == 404
    state["user"] = 1
    revised = change(desk, old, item={"kind": "task", "name": "Call office", "start_date": "2026-12-20"}).json()
    assert change(desk, old, count=1).status_code == 409
    assert client.delete(url, params=params).status_code == 409
    assert client.get("/desk").json()["items"] == [revised]
    params["revision"] = revised["revision"]
    assert client.delete(url, params=params).status_code == 204
    assert client.get("/desk").json()["items"] == []


@pytest.mark.parametrize("item", [
    dict(kind="task", name=" ", start_date="2026-12-18"),
    dict(kind="task", name="Call", start_date="2026-12-17"),
    dict(kind="task", name="Call", start_date="2026-12-18", time="25:00"),
    dict(kind="water", goal=0),
    dict(kind="reminder", name="Wash", weekdays=[]),
    dict(kind="reminder", name="Wash", weekdays=[7]),
])
def test_invalid_definitions(desk, item):
    assert create(desk, **item).status_code == 422
