import hashlib
import json
from collections import Counter, defaultdict
import pytz
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, text
from ..schemas import workout_schema
from ..models import workout_model, activity_model
from ..models.habit_model import HabitLog
from ..utils.time import get_user_today, get_user_timezone_from_db, utc_now, utc_today
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional

def get_workout_program_by_id(db: Session, program_id: int):
    """
    Retrieve a workout program by program ID
    """
    return db.query(workout_model.WorkoutProgram).filter(workout_model.WorkoutProgram.program_id == program_id).first()

def get_workout_program_by_user_and_id(db: Session, program_id: int, user_id: int):
    """
    Retrieve a workout program by program and user ID
    """
    return db.query(workout_model.WorkoutProgram).filter(
        workout_model.WorkoutProgram.program_id == program_id,
        workout_model.WorkoutProgram.user_id == user_id
    ).first()

def get_user_workout_programs(db: Session, user_id: int, include_archived: bool = False) -> Tuple[List[workout_model.WorkoutProgram], bool]:
    """
    Retrieve all of a user's workout programs
    """
    query = db.query(workout_model.WorkoutProgram).filter(workout_model.WorkoutProgram.user_id == user_id).options(
        joinedload(workout_model.WorkoutProgram.workout_days)
        .joinedload(workout_model.WorkoutDay.exercises)
    ).order_by(workout_model.WorkoutProgram.created_at.desc())

    if not include_archived:
        query = query.filter(workout_model.WorkoutProgram.status == 'active')
    
    programs = query.all()
    
    has_archived = db.query(workout_model.WorkoutProgram).filter(
        workout_model.WorkoutProgram.user_id == user_id,
        workout_model.WorkoutProgram.status == 'archived'
    ).first() is not None

    return programs, has_archived

def get_workout_day_by_name(db: Session, program_id: int, day_name: str):
    """
    Check if a specific day exists in a workout program.
    """
    return db.query(workout_model.WorkoutDay)\
        .filter(workout_model.WorkoutDay.program_id == program_id, workout_model.WorkoutDay.day_name == day_name)\
        .first()

def get_exercises_for_specific_day(db: Session, program_id: int, day_name: str):
    """
    Helper function that retrieves all exercises for a specific workout day of a program
    Useful for building the request body when logging a workout entry
    """
    return db.query(workout_model.ProgramExercise, workout_model.Exercise).\
        join(workout_model.WorkoutDay, workout_model.ProgramExercise.day_id == workout_model.WorkoutDay.day_id).\
        join(workout_model.Exercise, workout_model.ProgramExercise.exercise_id == workout_model.Exercise.exercise_id).\
        filter(
            workout_model.WorkoutDay.program_id == program_id,
            workout_model.WorkoutDay.day_name == day_name
        ).all()

def create_workout_program(db: Session, user_id: int, program: workout_schema.WorkoutProgramCreate):
    """
    Create a new workout program.
    """
    # Check if the program name already exists for the user
    existing_program = db.query(workout_model.WorkoutProgram).filter(
        workout_model.WorkoutProgram.user_id == user_id, 
        workout_model.WorkoutProgram.name == program.name
    ).first()

    if existing_program:
        raise ValueError("A program with this name already exists.")
    
    new_program = workout_model.WorkoutProgram(
        user_id=user_id,
        name=program.name,
        status='active',
        created_at=utc_now(),
        updated_at=utc_now()
    )
    db.add(new_program)
    db.flush()

    # Iterate over each day in the program
    for day in program.workout_days:
        new_day = workout_model.WorkoutDay(
            program_id=new_program.program_id,
            day_name=day.day_name
        )
        db.add(new_day)
        db.flush()

        # Iterate over each exercise in the day
        for exercise in day.exercises:
            
            new_program_exercise = workout_model.ProgramExercise(
                day_id=new_day.day_id,
                exercise_id=exercise.exercise_id,
                sets=exercise.sets,
                recommended_reps=exercise.recommended_reps,
                recommended_duration_seconds=exercise.recommended_duration_seconds
            )
            db.add(new_program_exercise)
            
    db.commit()
    db.refresh(new_program)

    new_program = db.query(workout_model.WorkoutProgram).options(
        joinedload(workout_model.WorkoutProgram.workout_days).joinedload(
            workout_model.WorkoutDay.exercises)
    ).filter(
        workout_model.WorkoutProgram.program_id == new_program.program_id
    ).first()

    return new_program

def create_user_exercise(db: Session, user_id: int, exercise: workout_schema.ExerciseCreate):
    new_exercise = workout_model.Exercise(
        name=exercise.name,
        description=exercise.description,
        instructions=exercise.instructions,
        primary_muscles=exercise.primary_muscles,
        secondary_muscles=exercise.secondary_muscles,
        category_id=exercise.category_id,
        muscle_group_id=exercise.muscle_group_id,
        equipment_id=exercise.equipment_id,
        difficulty_level_id=exercise.difficulty_level_id,
        exercise_type_id=exercise.exercise_type_id,
        is_global=exercise.is_global,
        tracking_type=getattr(exercise, "tracking_type", "reps") or "reps",
        user_id=user_id,
        created_at=utc_now(),
        updated_at=utc_now()
    )
    db.add(new_exercise)
    db.commit()
    db.refresh(new_exercise)
    return new_exercise

def edit_exercise(db: Session, exercise_id: int, user_id: int, exercise_update: workout_schema.ExerciseUpdate):
    # First, check if the exercise exists and belongs to the user
    exercise = db.query(workout_model.Exercise).filter(
        workout_model.Exercise.exercise_id == exercise_id,
        workout_model.Exercise.user_id == user_id
    ).first()

    if not exercise:
        return None

    # Update the exercise fields
    update_data = exercise_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(exercise, key, value)

    exercise.updated_at = utc_now()
    db.commit()
    db.refresh(exercise)
    return exercise

def delete_exercise(db: Session, exercise_id: int, user_id: int):
    exercise = db.query(workout_model.Exercise).filter(
        workout_model.Exercise.exercise_id == exercise_id,
        workout_model.Exercise.user_id == user_id,
        # TODO: only user-created exercises can be deleted but, users should have an option to publish their exercises to global library
        workout_model.Exercise.is_global == False
    ).first()

    if not exercise:
        return None

    # Check if the exercise is used in any workout programs
    program_exercise = db.query(workout_model.ProgramExercise).filter(
        workout_model.ProgramExercise.exercise_id == exercise_id
    ).first()

    if program_exercise:
        raise ValueError("Cannot delete exercise as it is used in one or more workout programs!")

    db.delete(exercise)
    db.commit()
    return exercise

def get_exercises(db: Session, user_id: Optional[int] = None):
    query = db.query(workout_model.Exercise).filter(
        workout_model.Exercise.is_global == True
    )
    if user_id is not None:
        query = query.union(
            db.query(workout_model.Exercise).filter(
                workout_model.Exercise.user_id == user_id
            )
        )
    # Alphabetical so the picker is scannable (the UNION above is otherwise
    # unordered). Case-insensitive sort done in Python to avoid DB-specific
    # collation differences across the union.
    return sorted(query.all(), key=lambda e: (e.name or '').lower())

def _as_utc(timestamp: datetime) -> datetime:
    # The session column is UTC without a timezone.
    return timestamp.astimezone(pytz.UTC) if timestamp.tzinfo else pytz.UTC.localize(timestamp)


def _user_timezone(db: Session, user_id: int):
    try:
        return pytz.timezone(get_user_timezone_from_db(db, user_id))
    except pytz.UnknownTimeZoneError:
        return pytz.UTC


def _write_sets(exercise, sets):
    existing = {s.set_number: s for s in exercise.sets}
    rows = []
    volume = intensity = 0
    for data in sets:
        weight, reps, duration = data.weight or 0, data.reps or 0, data.duration_seconds or 0
        row = existing.get(data.set_number) or workout_model.WorkoutSet(set_number=data.set_number)
        row.performed_weight = weight
        row.performed_reps = reps
        row.performed_duration_seconds = duration or None
        rows.append(row)
        set_volume = weight * (duration / 60.0 if duration else reps)
        volume += set_volume
        intensity += set_volume * (1 + reps / 30)

    exercise.sets = rows
    exercise.total_volume = round(volume, 2)
    exercise.total_intensity_score = round(intensity)


def _session_exercise_details(session):
    return [
        {
            "exercise_id": ex.exercise_id,
            "name": ex.exercise.name,
            "tracking_type": ex.exercise.tracking_type,
            "total_volume": ex.total_volume,
            "total_intensity_score": ex.total_intensity_score,
            "sets": [{
                "set_number": s.set_number,
                "weight": s.performed_weight,
                "reps": s.performed_reps,
                "duration_seconds": s.performed_duration_seconds,
            } for s in sorted(ex.sets, key=lambda row: row.set_number)],
        }
        for ex in sorted(session.exercises, key=lambda row: row.session_exercise_id)
    ]


class WorkoutEditConflict(Exception):
    pass


def _session_revision(session):
    # Edits can change only child rows, leaving the session timestamp untouched.
    lifts = [
        (ex.exercise_id, [
            (s.set_number, float(s.performed_weight or 0), s.performed_reps or 0, s.performed_duration_seconds or 0)
            for s in sorted(ex.sets, key=lambda row: row.set_number)
        ])
        for ex in sorted(session.exercises, key=lambda row: row.session_exercise_id)
    ]
    snapshot = json.dumps([session.session_id, session.day_id, lifts])
    return hashlib.sha256(snapshot.encode()).hexdigest()


def _session_details(session):
    return {
        "session_id": session.session_id,
        "revision": _session_revision(session),
        "user_id": session.user_id,
        "program_id": session.program_id,
        "program_name": session.workout_program.name,
        "day_id": session.day_id,
        "session_date": _as_utc(session.session_date),
        "exercises": _session_exercise_details(session),
    }


def log_workout_session(db: Session, session_data: workout_schema.WorkoutSessionCreate, user_id: int):
    program = get_workout_program_by_user_and_id(db, session_data.program_id, user_id)
    if not program:
        raise ValueError("Workout program not found or doesn't belong to the user")

    exercises = {pe.program_exercise_id: pe for day in program.workout_days
                 if session_data.day_id is None or day.day_id == session_data.day_id
                 for pe in day.exercises}
    session = workout_model.WorkoutSession(
        user_id=user_id,
        program_id=program.program_id,
        day_id=session_data.day_id,
        session_date=_as_utc(session_data.session_date).replace(tzinfo=None),
    )
    for data in session_data.exercises:
        pe = exercises.get(data.program_exercise_id)
        if not pe:
            raise ValueError("Exercise not found on this program day")
        exercise = workout_model.SessionExercise(exercise_id=pe.exercise_id)
        _write_sets(exercise, data.sets)
        session.exercises.append(exercise)

    db.add(session)
    db.flush()
    result = _session_details(session)
    db.commit()
    result["habit_payout"] = _complete_strength_habit(
        db, user_id, session_data.habit_id,
        total_volume=sum(ex["total_volume"] for ex in result["exercises"]),
        session_date=result["session_date"],
        session_id=result["session_id"],
    )
    return result


def update_workout_session(db: Session, user_id: int, session_id: int,
                           data: workout_schema.WorkoutSessionUpdate):
    session = db.query(workout_model.WorkoutSession).filter_by(
        user_id=user_id, session_id=session_id,
    ).with_for_update().first()
    if not session:
        return None

    today = get_user_today(db, user_id)
    if _as_utc(session.session_date).astimezone(_user_timezone(db, user_id)).date() != today:
        raise ValueError("Only today's workouts can be edited.")
    if data.revision != _session_revision(session):
        raise WorkoutEditConflict("This workout has changed since you opened it.")

    # Program edits replace program_exercise IDs. Keep previously logged exercises
    # editable even when they have since been removed from the program.
    saved = defaultdict(list)
    for exercise in sorted(session.exercises, key=lambda row: row.session_exercise_id):
        saved[exercise.exercise_id].append(exercise)
    allowed = Counter(ex.exercise_id for ex in session.exercises)
    day = session.workout_day
    if day and day.program_id == session.program_id:
        allowed |= Counter(pe.exercise_id for pe in day.exercises)
    if Counter(ex.exercise_id for ex in data.exercises) - allowed:
        raise ValueError("Exercise not found on this program day")
    for exercise in data.exercises:
        if len({s.set_number for s in exercise.sets}) != len(exercise.sets):
            raise ValueError("Set numbers must be unique for each exercise.")
        if any(not (s.weight or s.reps or s.duration_seconds) for s in exercise.sets):
            raise ValueError("Enter a weight, reps or time for each set.")

    updated = []
    for ex in data.exercises:
        matches = saved[ex.exercise_id]
        exercise = matches.pop(0) if matches else workout_model.SessionExercise(exercise_id=ex.exercise_id)
        _write_sets(exercise, ex.sets)
        updated.append(exercise)
    session.exercises = updated

    # A second workout or manually re-checked habit has no link to this session.
    log = db.query(HabitLog).filter_by(
        user_id=user_id, date=today, external_ref=f"workout:{session_id}",
    ).first()
    if log:
        log.value = sum(ex.total_volume for ex in updated) or None

    db.flush()
    result = _session_details(session)
    db.commit()
    return result


def _complete_strength_habit(db: Session, user_id: int, habit_id: int, total_volume: float,
                             session_date: datetime, session_id: int):
    """
    Complete the strength habit tied to a logged workout session (today's log).
    If no habit_id was passed, falls back to the user's single uncompleted
    strength-bucket habit; skips quietly when ambiguous or already logged.
    """
    try:
        from . import habit_crud
        from ..schemas import habit_schema
        from ..models.user_model import User

        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return None

        habit = None
        if habit_id:
            habit = habit_crud.get_user_habit(db, user_id, habit_id)
        else:
            today = get_user_today(db, user_id)
            candidates = [
                h for h in habit_crud.get_user_habits(db, user_id)
                if h.bucket and h.bucket.key == "strength_training" and h.habit_type == "standard"
            ]
            uncompleted = [
                h for h in candidates
                if today not in habit_crud._habit_log_dates(db, h.id)
            ]
            if len(uncompleted) == 1:
                habit = uncompleted[0]
            elif len(candidates) == 1:
                habit = candidates[0]

        if not habit or habit.status != "active":
            return None

        # The session timestamp is UTC; the habit log must be dated by the user's
        # *local* calendar day, or an evening session lands on tomorrow (UTC) and
        # trips the future-date guard.
        log_date = _as_utc(session_date).astimezone(_user_timezone(db, user_id)).date()

        payload = habit_schema.HabitLogCreate(
            value=total_volume or None,
            date=log_date,
        )
        return habit_crud.log_habit(db, user, habit.id, payload, external_ref=f"workout:{session_id}")
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Strength habit auto-complete failed (non-fatal)")
        return None

def get_workout_program_details(db: Session, program_id: int) -> List[Dict]:
    result = db.execute(
        text("""
        SELECT *
        FROM user_workout_program_details
        WHERE program_id = :program_id
        ORDER BY day_id, program_exercise_id
        """),
        {"program_id": program_id}
    ).fetchall()

    # Convert result to a list of dicts
    return [row._asdict() for row in result]

def get_workout_sessions(db: Session, user_id: int, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
    query = db.query(workout_model.WorkoutSession).filter(
        workout_model.WorkoutSession.user_id == user_id
    ).join(
        workout_model.WorkoutProgram
    ).options(
        joinedload(workout_model.WorkoutSession.workout_program),
        joinedload(workout_model.WorkoutSession.exercises).joinedload(workout_model.SessionExercise.exercise),
        joinedload(workout_model.WorkoutSession.exercises).joinedload(workout_model.SessionExercise.sets)
    ).order_by(workout_model.WorkoutSession.session_date.desc())

    if start_date:
        query = query.filter(workout_model.WorkoutSession.session_date >= start_date)
    if end_date:
        query = query.filter(workout_model.WorkoutSession.session_date <= end_date)

    return [_session_details(session) for session in query.all()]

def get_or_create_exercise(db: Session, exercise_name: str):
    exercise = db.query(workout_model.Exercise).filter(workout_model.Exercise.name == exercise_name).first()
    if not exercise:
        exercise = workout_model.Exercise(name=exercise_name)
        db.add(exercise)
        db.commit()
        db.refresh(exercise)
    return exercise

def get_user_workout_progress(db: Session, user_id: int, start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
    """
    Fetch workout progress data for a user over a specified time frame.
    """
    if not start_date:
        start_date = utc_now() - timedelta(days=30)  # Default to last 30 days
    if not end_date:
        end_date = utc_now()
    
    result = db.execute(
        text("""
        SELECT 
            exercise_name,
            session_date,
            SUM(total_volume) as total_volume,
            AVG(total_intensity_score) as avg_intensity,
            MAX(performed_weight) as max_weight,
            MAX(performed_reps) as max_reps
        FROM workout_progress_view
        WHERE user_id = :user_id AND session_date BETWEEN :start_date AND :end_date
        GROUP BY exercise_name, session_date
        ORDER BY exercise_name, session_date
        """),
        {"user_id": user_id, "start_date": start_date, "end_date": end_date}
    ).fetchall()

    return [row._asdict() for row in result]

def delete_workout_program(db: Session, program_id: int):
    """
    Delete a workout program based on the program ID.
    """
    db_program = get_workout_program_by_id(db, program_id)
    if not db_program:
        return None
    
    # Delete related workout sessions
    db.query(workout_model.WorkoutSession).filter(
        workout_model.WorkoutSession.program_id == program_id
    ).delete()

    # Delete related program exercises and workout days
    for day in db_program.workout_days:
        db.query(workout_model.ProgramExercise).filter(
            workout_model.ProgramExercise.day_id == day.day_id
        ).delete()
    db.query(workout_model.WorkoutDay).filter(
        workout_model.WorkoutDay.program_id == program_id
    ).delete()

    # Delete the program itself
    db.delete(db_program)
    db.commit()
    
    return db_program

def archive_workout_program(db: Session, program_id: int):
    """
    Archives a workout program based on the program ID. Preferred method for saving user's workout data
    """
    program = db.query(workout_model.WorkoutProgram).filter(workout_model.WorkoutProgram.program_id == program_id).first()
    if program:
        program.status = 'archived'
        program.archived_at = utc_now()
        db.commit()
        return {"detail": "Workout program archived successfully"}
    else:
        raise ValueError("Workout program not found")
    
def unarchive_workout_program(db: Session, program_id: int):
    """
    Unarchives a workout program based on the program ID.
    """
    program = db.query(workout_model.WorkoutProgram).filter(workout_model.WorkoutProgram.program_id == program_id).first()
    if program:
        program.status = 'active'
        program.archived_at = None
        db.commit()
        return {"detail": "Workout program unarchived successfully"}
    else:
        raise ValueError("Workout program not found")

def update_workout_program(db: Session, program_id: int, program_update: workout_schema.WorkoutProgramUpdate):
    db_program = get_workout_program_by_id(db, program_id)
    if not db_program:
        return None

    update_data = program_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if key != 'workout_days':
            setattr(db_program, key, value)
    
    if 'workout_days' in update_data:
        # Reconcile days in place: sessions reference day_id, so kept days must
        # survive the edit with their id intact. Each incoming day claims its
        # existing row by day_id (payloads without one create a new day).
        remaining = {d.day_id: d for d in db_program.workout_days}
        incoming = [
            (day_data, remaining.pop(day_data.get('day_id'), None))
            for day_data in update_data['workout_days']
        ]

        # Days dropped from the program: detach their sessions (day_id -> NULL,
        # session-context falls back to inferring the day) before deleting.
        for day in remaining.values():
            db.query(workout_model.WorkoutSession).filter(
                workout_model.WorkoutSession.day_id == day.day_id
            ).update({'day_id': None})
            db.query(workout_model.ProgramExercise).filter(
                workout_model.ProgramExercise.day_id == day.day_id
            ).delete()
            db.delete(day)

        for day_data, day in incoming:
            if day is None:
                day = workout_model.WorkoutDay(program_id=program_id, day_name=day_data['day_name'])
                db.add(day)
                db.flush()
            else:
                day.day_name = day_data['day_name']
                db.query(workout_model.ProgramExercise).filter(
                    workout_model.ProgramExercise.day_id == day.day_id
                ).delete()

            for exercise_data in day_data['exercises']:
                new_program_exercise = workout_model.ProgramExercise(
                    day_id=day.day_id,
                    exercise_id=exercise_data['exercise_id'],
                    sets=exercise_data['sets'],
                    recommended_reps=exercise_data.get('recommended_reps'),
                    recommended_duration_seconds=exercise_data.get('recommended_duration_seconds')
                )
                db.add(new_program_exercise)

    db_program.updated_at=utc_now()
    db.commit()
    db.refresh(db_program)
    return db_program

def get_last_performance(db: Session, user_id: int, program_id: int) -> dict:
    """
    Most recent performed sets per program-exercise, for in-logger reference
    ('what did I lift last time?'). Matched by exercise_id, so it carries across
    program edits and days that share an exercise. Returns
    { program_exercise_id: [ {set_number, weight, reps, duration_seconds}, ... ] }.
    """
    program_exercises = (
        db.query(workout_model.ProgramExercise)
        .join(workout_model.WorkoutDay,
              workout_model.ProgramExercise.day_id == workout_model.WorkoutDay.day_id)
        .filter(workout_model.WorkoutDay.program_id == program_id)
        .all()
    )

    result = {}
    for pe in program_exercises:
        latest = (
            db.query(workout_model.SessionExercise)
            .join(workout_model.WorkoutSession,
                  workout_model.SessionExercise.session_id == workout_model.WorkoutSession.session_id)
            .filter(
                workout_model.WorkoutSession.user_id == user_id,
                workout_model.SessionExercise.exercise_id == pe.exercise_id,
            )
            .order_by(workout_model.WorkoutSession.session_date.desc())
            .first()
        )
        if not latest:
            continue
        sets = (
            db.query(workout_model.WorkoutSet)
            .filter(workout_model.WorkoutSet.session_exercise_id == latest.session_exercise_id)
            .order_by(workout_model.WorkoutSet.set_number)
            .all()
        )
        if not sets:
            continue
        result[pe.program_exercise_id] = [
            {
                "set_number": s.set_number,
                "weight": s.performed_weight,
                "reps": s.performed_reps,
                "duration_seconds": s.performed_duration_seconds,
            }
            for s in sets
        ]
    return result


def get_session_context(db: Session, user_id: int, program_id: int) -> dict:
    """
    Context for opening the logger: which day to land on next, plus a summary of
    the last session. The logger cycles through the program's days in day_id order
    (the same order the program-details view and the UI grouping use), so the
    suggested day is the one *after* the last day performed, wrapping around.

    Today's saved sessions are ordered newest first in the user's calendar day.
    """
    days = (
        db.query(workout_model.WorkoutDay)
        .filter(workout_model.WorkoutDay.program_id == program_id)
        .order_by(workout_model.WorkoutDay.day_id)
        .all()
    )
    if not days:
        return {"suggested_day_id": None, "last_session": None, "today_sessions": []}

    day_names = {day.day_id: day.day_name for day in days}
    day_ids = list(day_names)
    tz = _user_timezone(db, user_id)
    today = get_user_today(db, user_id)

    def midnight_utc(day):
        local = tz.localize(datetime.combine(day, datetime.min.time()))
        return local.astimezone(pytz.UTC).replace(tzinfo=None)

    def summary(session):
        day_id = session.day_id if session.day_id in day_names else None
        return {
            "session_id": session.session_id,
            "revision": _session_revision(session),
            "day_id": day_id,
            "day_name": day_names.get(day_id),
            "session_date": _as_utc(session.session_date).astimezone(tz),
            "exercises": _session_exercise_details(session),
        }

    sessions = (
        db.query(workout_model.WorkoutSession)
        .filter_by(user_id=user_id, program_id=program_id)
        .options(
            joinedload(workout_model.WorkoutSession.exercises)
            .joinedload(workout_model.SessionExercise.exercise),
            joinedload(workout_model.WorkoutSession.exercises)
            .joinedload(workout_model.SessionExercise.sets),
        )
        .order_by(
            workout_model.WorkoutSession.session_date.desc(),
            workout_model.WorkoutSession.session_id.desc(),
        )
    )
    start = midnight_utc(today)
    current = sessions.filter(
        workout_model.WorkoutSession.session_date >= start,
        workout_model.WorkoutSession.session_date < midnight_utc(today + timedelta(days=1)),
    ).all()
    today_sessions = [summary(session) for session in current]
    latest = current[0] if current else sessions.filter(workout_model.WorkoutSession.session_date < start).first()
    last = today_sessions[0] if current else (summary(latest) if latest else None)
    if last and last["day_id"] is None:
        # Infer only for rotation. Editing a detached session must not add another day's lifts.
        day_id = _infer_session_day(db, program_id, latest, day_ids)
        last = {**last, "day_id": day_id, "day_name": day_names.get(day_id)}

    suggested_day_id = day_ids[0]
    if last and last["day_id"] in day_names:
        suggested_day_id = day_ids[(day_ids.index(last["day_id"]) + 1) % len(day_ids)]

    return {"suggested_day_id": suggested_day_id, "last_session": last, "today_sessions": today_sessions}


def _infer_session_day(db: Session, program_id: int, session, ordered_day_ids: List[int]):
    """
    Best-effort: pick the program day whose exercises overlap the session's
    exercises the most (ties broken by earliest day in the cycle). Returns a
    day_id or None. Used only for sessions logged before day_id was tracked.
    """
    session_exercise_ids = {se.exercise_id for se in session.exercises}
    if not session_exercise_ids:
        return None

    rows = (
        db.query(workout_model.ProgramExercise.exercise_id, workout_model.WorkoutDay.day_id)
        .join(workout_model.WorkoutDay,
              workout_model.ProgramExercise.day_id == workout_model.WorkoutDay.day_id)
        .filter(workout_model.WorkoutDay.program_id == program_id)
        .all()
    )
    overlap = {}
    for exercise_id, day_id in rows:
        if exercise_id in session_exercise_ids:
            overlap[day_id] = overlap.get(day_id, 0) + 1

    if not overlap:
        return None
    # Max overlap; tie -> earliest day in program order.
    return min(overlap, key=lambda d: (-overlap[d], ordered_day_ids.index(d)))


def get_running_progress(db: Session, user_id: int):
    running_logs = db.query(activity_model.UserActivities).filter(
        activity_model.UserActivities.user_id == user_id,
        activity_model.UserActivities.activity_type == "run"
    ).order_by(activity_model.UserActivities.date).all()

    if not running_logs:
        return None

    total_distance = sum(log.distance for log in running_logs)
    total_duration = sum(log.duration for log in running_logs)
    
    return {
        "totalDistance": total_distance,
        "totalDuration": total_duration,
        "longestRun": max(log.distance for log in running_logs),
        "fastestPace": min(log.duration / log.distance for log in running_logs if log.distance > 0),
        "history": [{"date": log.date, "distance": log.distance, "duration": log.duration} for log in running_logs]
    }
    # # Get running data for the last 30 days
    # thirty_days_ago = utc_now() - timedelta(days=30)
    # running_logs = db.query(activity_model.UserActivities).filter(
    #     activity_model.UserActivities.user_id == user_id,
    #     activity_model.UserActivities.activity_type == "run",
    #     activity_model.UserActivities.date >= thirty_days_ago
    # ).order_by(activity_model.UserActivities.date).all()

    # running_progress = [
    #     {
    #         "date": log.date.strftime("%Y-%m-%d"),
    #         "distance": log.distance,
    #         "duration": log.duration,
    #         "pace": log.duration / log.distance if log.distance > 0 else 0
    #     } for log in running_logs
    # ]

    # total_distance = sum(log.distance for log in running_logs)
    # total_duration = sum(log.duration for log in running_logs)
    # average_pace = total_duration / total_distance if total_distance > 0 else 0
    # fastest_run = min((log.duration / log.distance if log.distance > 0 else float('inf') for log in running_logs), default=0)

    # return {
    #     "runningProgress": running_progress,
    #     "totalDistance": total_distance,
    #     "totalDuration": total_duration,
    #     "averagePace": average_pace,
    #     "fastestRun": fastest_run
    # }

def get_weight_progress(db: Session, user_id: int):
    weight_logs = db.query(activity_model.WeightTracking).filter(
        activity_model.WeightTracking.user_id == user_id
    ).order_by(activity_model.WeightTracking.date).all()

    if not weight_logs:
        return None

    # Source of truth for the goal is the Weigh-in habit's target_value (set in
    # Manage Habits); the legacy WeightTracking.weight_goal only updates when a new
    # weigh-in is logged, so reading it alone hid a freshly-set goal.
    from ..models import habit_model
    weigh_in = db.query(habit_model.Habit).filter(
        habit_model.Habit.user_id == user_id,
        habit_model.Habit.measurement_kind == "weight",
    ).order_by(habit_model.Habit.status.desc()).first()  # 'active' before 'archived'
    goal = weigh_in.target_value if weigh_in and weigh_in.target_value is not None \
        else weight_logs[-1].weight_goal

    return {
        "current": weight_logs[-1].weight,
        "goal": goal,
        "lowest": min(log.weight for log in weight_logs),
        "highest": max(log.weight for log in weight_logs),
        "change": weight_logs[-1].weight - weight_logs[0].weight,
        "history": [{"date": log.date, "weight": log.weight} for log in weight_logs]
    }

    # weight_progress = [
    #     {
    #         "date": log.date.strftime("%Y-%m-%d"),
    #         "weight": log.weight
    #     } for log in weight_logs
    # ]

    # starting_weight = weight_logs[0].weight if weight_logs else None
    # current_weight = weight_logs[-1].weight if weight_logs else None
    # weight_goal = weight_logs[-1].weight_goal if weight_logs else None
    # total_weight_change = current_weight - starting_weight if starting_weight and current_weight else 0

    # return {
    #     "weightLogs": weight_progress,
    #     "startingWeight": starting_weight,
    #     "currentWeight": current_weight,
    #     "weightGoal": weight_goal,
    #     "totalWeightChange": total_weight_change
    # }

def get_strength_progression(db: Session, user_id: int) -> dict:
    """
    Gym progression over time, per exercise: top-set weight and estimated 1RM
    (Epley, rep factor capped at 12 where the estimate stays honest) for each
    session, plus deltas vs the previous session and all-time bests.
    """
    sessions = (
        db.query(workout_model.WorkoutSession)
        .filter(workout_model.WorkoutSession.user_id == user_id)
        .options(
            joinedload(workout_model.WorkoutSession.workout_program),
            joinedload(workout_model.WorkoutSession.workout_day),
            joinedload(workout_model.WorkoutSession.exercises)
            .joinedload(workout_model.SessionExercise.exercise),
            joinedload(workout_model.WorkoutSession.exercises)
            .joinedload(workout_model.SessionExercise.sets),
        )
        .order_by(workout_model.WorkoutSession.session_date,
                  workout_model.WorkoutSession.session_id)
        .all()
    )

    def e1rm(weight, reps):
        return weight * (1 + min(reps, 12) / 30)

    tz = _user_timezone(db, user_id)
    by_exercise = {}
    session_log = []
    for session in sessions:
        log_entry = {
            "date": _as_utc(session.session_date).astimezone(tz).date().isoformat(),
            "program": session.workout_program.name if session.workout_program else None,
            "day": session.workout_day.day_name if session.workout_day else None,
            "exercises": [],
        }
        for se in session.exercises:
            name = se.exercise.name if se.exercise else "Unknown"
            all_sets = sorted(se.sets, key=lambda s: s.set_number or 0)
            log_entry["exercises"].append({
                "name": name,
                "sets": [
                    {
                        "weight": s.performed_weight,
                        "reps": s.performed_reps,
                        "duration_seconds": s.performed_duration_seconds,
                    }
                    for s in all_sets
                ],
            })

            rep_sets = [
                (s.performed_weight or 0, s.performed_reps or 0)
                for s in all_sets
                if (s.performed_reps or 0) > 0 and (s.performed_weight or 0) > 0
            ]
            if not rep_sets:
                continue
            top_weight, top_reps = max(rep_sets, key=lambda t: (t[0], t[1]))
            point = {
                "date": log_entry["date"],
                "top_weight": top_weight,
                "top_set": f"{top_weight:g}x{top_reps}",
                "e1rm": round(max(e1rm(w, r) for w, r in rep_sets), 1),
                "volume": round(sum(w * r for w, r in rep_sets)),
            }
            ex = by_exercise.setdefault(name, {"name": name, "sessions": []})
            # Two sessions on one date keep the better numbers for that day.
            if ex["sessions"] and ex["sessions"][-1]["date"] == point["date"]:
                prev = ex["sessions"][-1]
                total_volume = prev["volume"] + point["volume"]
                if point["e1rm"] >= prev["e1rm"]:
                    prev.update(point)
                prev["volume"] = total_volume
            else:
                ex["sessions"].append(point)

        if log_entry["exercises"]:
            session_log.append(log_entry)

    exercises = []
    for ex in by_exercise.values():
        points = ex["sessions"]
        # PR flags: a point beats every earlier one (first session is baseline, not a PR).
        best_w = best_e = None
        for point in points:
            point["pr_weight"] = best_w is not None and point["top_weight"] > best_w
            point["pr_e1rm"] = best_e is not None and point["e1rm"] > best_e
            best_w = point["top_weight"] if best_w is None else max(best_w, point["top_weight"])
            best_e = point["e1rm"] if best_e is None else max(best_e, point["e1rm"])
        latest = points[-1]
        previous = points[-2] if len(points) > 1 else None
        exercises.append({
            **ex,
            "best_weight": max(p["top_weight"] for p in points),
            "best_e1rm": max(p["e1rm"] for p in points),
            "latest": latest,
            "delta_weight": round(latest["top_weight"] - previous["top_weight"], 1) if previous else None,
            "delta_e1rm": round(latest["e1rm"] - previous["e1rm"], 1) if previous else None,
            "sessions_count": len(points),
            "last_date": latest["date"],
        })
    # Most recently trained first, most established next.
    exercises.sort(key=lambda e: (e["last_date"], e["sessions_count"]), reverse=True)

    cutoff_30d = (get_user_today(db, user_id) - timedelta(days=30)).isoformat()
    return {
        "exercises": exercises,
        "summary": {
            "total_sessions": len(session_log),
            "sessions_30d": sum(1 for s in session_log if s["date"] >= cutoff_30d),
            "prs_30d": sum(
                1 for e in exercises for p in e["sessions"]
                if p["date"] >= cutoff_30d and (p["pr_weight"] or p["pr_e1rm"])
            ),
        },
        # Full history, newest first — feeds the session-log sheet.
        "session_history": list(reversed(session_log)),
    }


def get_workout_progress(db: Session, user_id: int):
    sessions = db.query(workout_model.WorkoutSession).filter(
        workout_model.WorkoutSession.user_id == user_id
    ).options(
        joinedload(workout_model.WorkoutSession.workout_program),
        joinedload(workout_model.WorkoutSession.exercises).joinedload(workout_model.SessionExercise.exercise),
        joinedload(workout_model.WorkoutSession.exercises).joinedload(workout_model.SessionExercise.sets)
    ).order_by(workout_model.WorkoutSession.session_date.desc()).all()

    return {
        "sessions": [
            workout_schema.WorkoutSession(
                session_id=session.session_id,
                revision=_session_revision(session),
                user_id=session.user_id,
                program_id=session.program_id,
                program_name=session.workout_program.name,
                session_date=session.session_date,
                exercises=[
                    workout_schema.SessionExercise(
                        exercise_id=exercise.exercise_id,
                        name=exercise.exercise.name,
                        sets=[
                            workout_schema.ExerciseSet(
                                set_number=set.set_number,
                                weight=set.performed_weight,
                                reps=set.performed_reps
                            ) for set in exercise.sets
                        ],
                        total_volume=exercise.total_volume,
                        total_intensity_score=exercise.total_intensity_score
                    ) for exercise in session.exercises
                ]
            ) for session in sessions
        ]
    }
