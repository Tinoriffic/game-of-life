from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.auth_utils import generate_tokens
from app.dependencies import get_db
from app.models import Skill, User, workout_model as wm
from app.models.habit_model import Bucket, DayCompletion, Habit, HabitLog, PlayerXPEvent
from app.routers import workout_router
from app.utils import time


SESSIONS = "/users/1/workout-sessions"
CONTEXT = "/users/1/workout-programs/1/session-context"
UPDATE = {"exercises": [{"exercise_id": 10, "sets": [{"set_number": 1, "weight": 125, "reps": 8}]}]}


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(time, "get_user_date", lambda tz: date(2026, 3, 8))
    user = User(id=1, username="athlete", email="a@example.com", timezone="America/New_York")
    program = wm.WorkoutProgram(program_id=1, user=user, name="PPL")
    for day_id, name, lifts in [(1, "Push", ["Press", "Plank"]), (2, "Pull", ["Row"])]:
        day = wm.WorkoutDay(day_id=day_id, day_name=name, workout_program=program)
        for i, lift in enumerate(lifts):
            exercise = wm.Exercise(
                exercise_id=10 * day_id + i, name=lift, tracking_type="time" if lift == "Plank" else "reps",
                category_id=1, muscle_group_id=1, equipment_id=1, difficulty_level_id=1, exercise_type_id=1,
            )
            day.exercises.append(wm.ProgramExercise(exercise=exercise, sets=3))
    bucket = Bucket(key="strength_training", name="Strength", attribute="Strength", detail_kind="volume")
    db.add(Habit(id=1, user=user, program=program, name="Strength", bucket=bucket))
    db.add(Skill(user=user, name="Strength", xp=0))
    db.add(User(id=2, username="other", email="other@example.com"))
    db.commit()
    app = FastAPI()
    app.include_router(workout_router.router)
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        client.headers.update({"Authorization": f"Bearer {generate_tokens(user)[0]}"})
        yield client


def log(client, when="2026-03-09T03:59:59Z"):
    response = client.post(SESSIONS, json={
        "program_id": 1, "day_id": 1, "habit_id": 1, "session_date": when,
        "exercises": [{"program_exercise_id": 1, "sets": [
            {"set_number": 1, "weight": 100, "reps": 5},
            {"set_number": 3, "weight": 100, "reps": 4},
        ]}],
    })
    assert response.status_code == 200, response.text
    return response.json()


def xp_snapshot(db):
    return (
        db.get(User, 1).player_xp,
        db.query(Skill).one().xp,
        db.query(HabitLog).one().attribute_xp,
        db.query(DayCompletion).one().completed_count,
        db.query(PlayerXPEvent).count(),
    )


def test_stale_draft_cannot_overwrite_another_devices_correction(client, db):
    log(client)
    pc = client.get(CONTEXT).json()["today_sessions"][0]
    phone = client.get(CONTEXT).json()["today_sessions"][0]
    before = xp_snapshot(db)

    def save(draft):
        return client.put(f"{SESSIONS}/1", json={
            "revision": draft["revision"],
            "exercises": [{"exercise_id": 10, "sets": draft["exercises"][0]["sets"]}],
        })

    pc["exercises"][0]["sets"][0]["weight"] = 125
    phone["exercises"][0]["sets"][1]["reps"] = 8
    first = save(pc)
    assert first.status_code == 200
    assert first.json()["revision"] != phone["revision"]
    assert save(phone).status_code == 409
    assert client.get(SESSIONS).json() == [first.json()]
    assert db.query(HabitLog).one().value == 1025
    latest = client.get(CONTEXT).json()["today_sessions"][0]
    latest["exercises"][0]["sets"][1]["reps"] = 8
    assert save(latest).status_code == 200
    assert db.query(HabitLog).one().value == 1425
    assert xp_snapshot(db) == before


def test_edit_requires_a_revision(client):
    log(client)
    assert client.put(f"{SESSIONS}/1", json=UPDATE).status_code == 422


def edit(client, session, changes=UPDATE):
    return client.put(f"{SESSIONS}/{session['session_id']}", json={**changes, "revision": session["revision"]})


def test_same_day_replacement_preserves_identity_and_payout(client, db):
    created = log(client)
    assert created["habit_payout"]["log"]["date"] == "2026-03-08"
    before = xp_snapshot(db)
    assert before[0] > 0 and before[1] > 0
    context = client.get(CONTEXT).json()
    assert context["suggested_day_id"] == 2
    assert context["today_sessions"] == [context["last_session"]]
    assert [s["set_number"] for s in context["last_session"]["exercises"][0]["sets"]] == [1, 3]
    payload = {"exercises": [
        *UPDATE["exercises"],
        {"exercise_id": 11, "sets": [{"set_number": 2, "weight": 20, "duration_seconds": 45}]},
    ]}
    saved = created
    for _ in range(2):
        response = edit(client, saved, payload)
        assert response.status_code == 200, response.text
        saved = response.json()
        assert saved["habit_payout"] is None
        for key in ("session_id", "day_id", "program_id", "session_date"):
            assert saved[key] == created[key]
        press, plank = saved["exercises"]
        assert (press["total_volume"], press["total_intensity_score"]) == (1000, 1267)
        assert plank["total_volume"] == 15
        assert db.query(HabitLog).one().value == 1015
        assert db.query(wm.WorkoutSet).count() == 2
        assert xp_snapshot(db) == before
        assert client.get(SESSIONS).json() == [saved]
    assert client.get(CONTEXT).json()["last_session"]["exercises"][1]["sets"][0]["duration_seconds"] == 45
    assert edit(client, saved).status_code == 200
    assert db.query(wm.SessionExercise).count() == db.query(wm.WorkoutSet).count() == 1
    assert db.query(HabitLog).one().value == 1000


def test_multiple_sessions_are_independently_editable_on_dst_day(client, db):
    first = log(client, "2026-03-08T05:00:00Z")
    second = log(client)
    assert [s["session_id"] for s in client.get(CONTEXT).json()["today_sessions"]] == [2, 1]
    before = xp_snapshot(db)
    assert edit(client, second).status_code == 200
    assert db.query(HabitLog).one().value == 900
    stats = client.get("/users/1/strength-progression").json()
    assert [s["date"] for s in stats["session_history"]] == ["2026-03-08", "2026-03-08"]
    assert stats["exercises"][0]["latest"]["volume"] == 1900
    assert edit(client, first).status_code == 200
    assert db.query(HabitLog).one().value == 1000
    assert xp_snapshot(db) == before


def test_local_midnight_closes_an_open_editor(client, monkeypatch):
    saved = log(client)
    assert client.get(CONTEXT).json()["today_sessions"]
    monkeypatch.setattr(time, "get_user_date", lambda tz: date(2026, 3, 9))
    context = client.get(CONTEXT).json()
    assert not context["today_sessions"]
    assert context["last_session"]["day_name"] == "Push"
    assert edit(client, saved).status_code == 400
    assert client.get(SESSIONS).json()[0]["exercises"][0]["total_volume"] == 900


def test_inferred_day_only_drives_rotation_not_available_lifts(client, db):
    log(client)
    db.get(wm.WorkoutSession, 1).day_id = None
    db.commit()
    context = client.get(CONTEXT).json()
    assert context["last_session"]["day_id"] == 1
    assert context["suggested_day_id"] == 2
    assert context["today_sessions"][0]["day_id"] is None
    result = edit(client, context["today_sessions"][0])
    assert result.status_code == 200
    unsaved = {"exercises": [{"exercise_id": 11, "sets": [{"set_number": 1, "duration_seconds": 30}]}]}
    assert edit(client, result.json(), unsaved).status_code == 400


@pytest.mark.parametrize("when", ["2026-03-08T04:59:59Z", "2026-03-09T04:00:00Z"])
def test_session_outside_local_day_is_read_only(client, when):
    saved = log(client, when)
    assert not client.get(CONTEXT).json()["today_sessions"]
    assert edit(client, saved).status_code == 400
    assert len(client.get(SESSIONS).json()) == 1


def test_rejects_missing_or_foreign_session_and_identity(client, db):
    saved = log(client)
    client.headers.update({"Authorization": f"Bearer {generate_tokens(db.get(User, 2))[0]}"})
    assert edit(client, saved).status_code == 403
    assert client.put("/users/2/workout-sessions/1", json={**UPDATE, "revision": saved["revision"]}).status_code == 404
    assert client.get(CONTEXT).status_code == 403
    assert client.get(SESSIONS).status_code == 403
    del client.headers["Authorization"]
    assert edit(client, saved).status_code == 401


@pytest.mark.parametrize("invalid", [
    {"exercises": []},
    {**UPDATE, "session_date": "2026-03-08T01:00:00Z"},
    {"exercises": [{"exercise_id": 20, "sets": [{"set_number": 1, "reps": 2}]}]},
    {"exercises": [{"exercise_id": 10, "sets": [{"set_number": 1, "reps": -1}]}]},
    {"exercises": [{"exercise_id": 10, "sets": [{"set_number": 1, "reps": 1}] * 2}]},
])
def test_rejects_invalid_edits_without_changing_saved_sets(client, invalid):
    saved = log(client)
    before = client.get(SESSIONS).json()
    assert edit(client, saved, invalid).status_code in (400, 422)
    assert client.get(SESSIONS).json() == before
