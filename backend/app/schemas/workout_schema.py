from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Optional, List

# Create schemas
class ExerciseCreate(BaseModel):
    name: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    primary_muscles: Optional[str] = None
    secondary_muscles: Optional[str] = None
    category_id: int
    muscle_group_id: int
    equipment_id: int
    difficulty_level_id: int
    exercise_type_id: int
    is_global: bool = False
    tracking_type: str = "reps"   # 'reps' | 'time'

class ProgramExerciseCreate(BaseModel):
    exercise_id: int
    sets: int
    recommended_reps: Optional[int] = None
    recommended_duration_seconds: Optional[int] = None

class WorkoutDay(BaseModel):
    day_id: int
    program_id: int
    day_name: str

class WorkoutDayCreate(BaseModel):
    day_name: str
    exercises: List[ProgramExerciseCreate]

class WorkoutDayUpdate(WorkoutDayCreate):
    day_id: Optional[int] = None

class WorkoutProgramCreate(BaseModel):
    name: str
    workout_days: List[WorkoutDayCreate]

class WorkoutSetCreate(BaseModel):
    set_number: int = Field(gt=0)
    weight: float | None = Field(None, ge=0, allow_inf_nan=False)
    reps: int | None = Field(None, ge=0)
    duration_seconds: int | None = Field(None, ge=0)

class SessionExerciseCreate(BaseModel):
    program_exercise_id: int
    sets: List[WorkoutSetCreate]

class WorkoutSessionCreate(BaseModel):
    program_id: int
    day_id: Optional[int] = None  # which program day was performed (drives next-day suggestion)
    session_date: datetime
    exercises: List[SessionExerciseCreate]
    habit_id: Optional[int] = None  # strength habit this session completes (v1.0.0 daily loop)

class SessionExerciseUpdate(BaseModel):
    exercise_id: int
    sets: List[WorkoutSetCreate] = Field(min_length=1)

class WorkoutSessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(min_length=64, max_length=64)
    exercises: List[SessionExerciseUpdate] = Field(min_length=1)

# Read schemas
class Exercise(BaseModel):
    exercise_id: int
    name: str
    description: Optional[str]
    instructions: Optional[str]
    primary_muscles: Optional[str]
    secondary_muscles: Optional[str]
    category_id: int
    muscle_group_id: int
    equipment_id: int
    difficulty_level_id: int
    exercise_type_id: int
    is_global: bool
    user_id: Optional[int]
    tracking_type: str = "reps"
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ExerciseSet(BaseModel):
    set_number: int
    weight: Optional[float] = None
    reps: int
    duration_seconds: Optional[int] = None

    class Config:
        from_attributes = True

class ProgramExercise(BaseModel):
    program_exercise_id: int
    exercise_id: int
    sets: int
    recommended_reps: Optional[int]
    recommended_duration_seconds: Optional[int]

    class Config:
        from_attributes = True

class WorkoutDay(BaseModel):
    day_id: int
    program_id: int
    day_name: str
    exercises: List[ProgramExercise]

    class Config:
        from_attributes = True

class WorkoutProgram(BaseModel):
    program_id: int
    user_id: int
    name: str
    status: str
    created_at: datetime
    updated_at: datetime
    archived_at: Optional[datetime] = None
    workout_days: List[WorkoutDay]

    class Config:
        from_attributes = True

class SessionExercise(BaseModel):
    exercise_id: int
    name: str
    total_volume: float
    total_intensity_score: float
    sets: List[ExerciseSet]

    class Config:
        from_attributes = True

class WorkoutSession(BaseModel):
    session_id: int
    revision: str
    user_id: int
    program_id: int
    program_name: str
    day_id: Optional[int] = None
    session_date: datetime
    exercises: List[SessionExercise]
    habit_payout: Optional[dict] = None

    class Config:
        from_attributes = True

# Update schemas
class ExerciseUpdate(BaseModel):
    name: Optional[str]
    description: Optional[str]
    instructions: Optional[str]
    primary_muscles: Optional[str]
    secondary_muscles: Optional[str]
    category_id: Optional[int]
    muscle_group_id: Optional[int]
    equipment_id: Optional[int]
    difficulty_level_id: Optional[int]
    exercise_type_id: Optional[int]

class WorkoutProgramUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None
    workout_days: Optional[List[WorkoutDayUpdate]] = None

# List schemas
class ExerciseList(BaseModel):
    exercises: List[Exercise]

class WorkoutProgramList(BaseModel):
    programs: List[WorkoutProgram]

class WorkoutSessionList(BaseModel):
    sessions: List[WorkoutSession]

# Response schemas
class WorkoutProgramsResponse(BaseModel):
    programs: List[WorkoutProgram]
    has_archived: bool
    
    class Config:
        from_attributes = True

class WorkoutProgressResponse(BaseModel):
    sessions: List[WorkoutSession]

    class Config:
        from_attributes = True
