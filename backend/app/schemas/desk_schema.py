from datetime import date
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Weekday = Annotated[int, Field(strict=True, ge=0, le=6)]


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["task"]
    name: Name
    start_date: date
    time: str | None = Field(default=None, pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class Reminder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["reminder"]
    name: Name
    weekdays: set[Weekday] = Field(min_length=1, max_length=7)


class Water(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["water"]
    goal: int = Field(strict=True, ge=1, le=99)


Definition = Annotated[Union[Task, Reminder, Water], Field(discriminator="kind")]


class Create(BaseModel):
    day: date
    item: Definition


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date
    revision: int
    item: Definition | None = None
    count: int | None = Field(default=None, strict=True, ge=0, le=99)

    @model_validator(mode="after")
    def single_change(self):
        if (self.item is None) == (self.count is None):
            raise ValueError("Provide either an updated item or its progress")
        return self
