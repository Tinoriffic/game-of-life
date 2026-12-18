import logging
from fastapi import FastAPI
from dotenv import load_dotenv
load_dotenv()

from .oauth2_config import OAuth2Config
from .cors import setup_cors
from .routers import oauth2_router, user_router, activity_router, skill_router, workout_router, challenge_router, admin_router, habit_router, focus_router, strava_router
from . import models
from .routers import desk_router
from .database import engine, SessionLocal

models.Base.metadata.create_all(bind=engine)

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)


def _bootstrap():
    """Idempotent startup migration + seed for the v1.0.0 habit overhaul."""
    from sqlalchemy import text
    with engine.connect() as conn:
        conn.execute(text("ALTER TABLE desk_items ENABLE ROW LEVEL SECURITY"))
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS player_xp INTEGER NOT NULL DEFAULT 0"
        ))
        # Workout-program link + measurement goal on habits (workout integration).
        conn.execute(text(
            "ALTER TABLE habits ADD COLUMN IF NOT EXISTS program_id INTEGER "
            "REFERENCES workout_programs(program_id) ON DELETE SET NULL"
        ))
        conn.execute(text(
            "ALTER TABLE habits ADD COLUMN IF NOT EXISTS target_value DOUBLE PRECISION"
        ))
        # Timed exercises (Workout Logger).
        conn.execute(text(
            "ALTER TABLE exercises ADD COLUMN IF NOT EXISTS tracking_type VARCHAR NOT NULL DEFAULT 'reps'"
        ))
        conn.execute(text(
            "ALTER TABLE workout_sets ADD COLUMN IF NOT EXISTS performed_duration_seconds INTEGER"
        ))
        # Cardio logs minutes + seconds, so duration must hold fractional minutes.
        conn.execute(text(
            "ALTER TABLE habit_logs ALTER COLUMN duration_minutes TYPE DOUBLE PRECISION"
        ))
        # Click tracking: per-user feature gates + focus settings.
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS feature_flags JSON NOT NULL DEFAULT '{}'"
        ))
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS click_daily_target DOUBLE PRECISION NOT NULL DEFAULT 2.0"
        ))
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS focus_ritual JSON"
        ))
        # Focus session pause support.
        conn.execute(text(
            "ALTER TABLE focus_sessions ADD COLUMN IF NOT EXISTS paused_seconds "
            "DOUBLE PRECISION NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "ALTER TABLE focus_sessions ADD COLUMN IF NOT EXISTS pause_started_at TIMESTAMP"
        ))
        # Habit-log provenance (Strava import + future sources).
        conn.execute(text(
            "ALTER TABLE habit_logs ADD COLUMN IF NOT EXISTS source VARCHAR NOT NULL DEFAULT 'manual'"
        ))
        conn.execute(text(
            "ALTER TABLE habit_logs ADD COLUMN IF NOT EXISTS external_ref VARCHAR"
        ))
        # Neutral muscle group so an exercise can be created with just name + tracking
        # (mirrors the existing "Other" equipment). Preselected by the create form.
        conn.execute(text(
            "INSERT INTO exercise_muscle_groups (name) SELECT 'Other' "
            "WHERE NOT EXISTS (SELECT 1 FROM exercise_muscle_groups WHERE name = 'Other')"
        ))
        conn.execute(text(
            "INSERT INTO exercise_equipment (name) SELECT 'Smith Machine' "
            "WHERE NOT EXISTS (SELECT 1 FROM exercise_equipment WHERE name = 'Smith Machine')"
        ))
        conn.commit()

    from .seeds.bucket_seed import seed_buckets
    from .seeds.exercise_seed import seed_exercises
    db = SessionLocal()
    try:
        seed_buckets(db)
        seed_exercises(db)
    finally:
        db.close()


_bootstrap()

app = FastAPI()

setup_cors(app)

oauth2_config = OAuth2Config()

app.include_router(oauth2_router.router)
app.include_router(activity_router.router)
app.include_router(skill_router.router)
app.include_router(user_router.router)
app.include_router(workout_router.router)
app.include_router(challenge_router.router)
app.include_router(admin_router.router)
app.include_router(habit_router.router)
app.include_router(desk_router.router)
app.include_router(focus_router.router)
app.include_router(strava_router.router)


# Example Routes
@app.get("/")
def read_root():
    return {"message": "Welcome to the Game of Life!"}

@app.get("/endpoint")
async def read_root():
    return {"message": "Hello from the backend (FastAPI)!"}

@app.get("/items/{item_id}")
def read_item(item_id: int, query_param: str = None):
    return {"item_id": item_id, "query_param": query_param}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True, log_level="debug")
