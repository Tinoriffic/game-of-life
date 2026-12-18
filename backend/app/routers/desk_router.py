from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..auth.auth_utils import get_current_user
from ..dependencies import get_db
from ..models.desk_model import DeskItem
from ..models.user_model import User
from ..schemas import desk_schema as schema
from ..utils.time import get_user_today

router = APIRouter(prefix="/desk", tags=["desk"])


def check_day(db, user, day):
    if day != get_user_today(db, user.id):
        raise HTTPException(409, "The day changed. Refresh before saving.")


def load_item(db, user, item_id, revision):
    row = db.query(DeskItem).filter_by(user_id=user.id, id=item_id).first()
    if not row:
        raise HTTPException(404, "Task or reminder no longer available.")
    if revision != row.revision:
        raise HTTPException(409, "This item changed elsewhere. Reopen it to see the latest.")
    return row


def configure(row, item, day):
    if isinstance(item, schema.Task):
        if item.start_date < day and row.start_date != item.start_date:
            raise HTTPException(422, "Choose today or a future date.")
        row.name, row.start_date, row.time = item.name, item.start_date, item.time
    elif isinstance(item, schema.Reminder):
        row.name, row.weekdays = item.name, sorted(item.weekdays)
    else:
        row.name, row.goal = "Water", item.goal
        if row.progress_date == day:
            row.count = min(row.count, row.goal)


def commit(db):
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(409, "This item changed elsewhere. Reopen it to see the latest.")


def serialize(row, today):
    return {
        "id": row.id, "kind": row.kind, "name": row.name, "revision": row.revision,
        "start_date": row.start_date, "time": row.time, "weekdays": row.weekdays,
        "goal": row.goal, "count": row.count if row.progress_date == today else 0,
    }


@router.get("")
def get_desk(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    today = get_user_today(db, user.id)
    # One-offs persist until checked. Recurring progress belongs only to its local date.
    rows = db.query(DeskItem).filter(
        DeskItem.user_id == user.id,
        or_(DeskItem.kind != "task", DeskItem.count == 0, DeskItem.progress_date == today),
    ).order_by(DeskItem.id).all()
    return {"date": today, "items": [serialize(row, today) for row in rows]}


@router.post("", status_code=201)
def create(body: schema.Create, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    check_day(db, user, body.day)
    row = DeskItem(user_id=user.id, kind=body.item.kind)
    configure(row, body.item, body.day)
    db.add(row)
    try:
        commit(db)
    except IntegrityError:
        db.rollback()
        if row.kind == "water":
            raise HTTPException(409, "A water counter already exists.")
        raise
    return serialize(row, body.day)


@router.patch("/{item_id}")
def change(item_id: int, body: schema.Change, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    check_day(db, user, body.day)
    row = load_item(db, user, item_id, body.revision)
    if row.kind == "task" and row.count and row.progress_date != body.day:
        raise HTTPException(409, "This task was finished on a previous day.")
    if body.item:
        if body.item.kind != row.kind or (row.kind == "task" and row.count):
            raise HTTPException(422, "Undo the check before editing a completed task.")
        configure(row, body.item, body.day)
    else:
        if ((row.start_date and row.start_date > body.day) or
                (row.weekdays and body.day.weekday() not in row.weekdays) or body.count > row.goal):
            raise HTTPException(422, "Invalid progress for today.")
        row.progress_date, row.count = body.day, body.count
    commit(db)
    return serialize(row, body.day)


@router.delete("/{item_id}", status_code=204)
def remove(item_id: int, revision: int, day: date, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    check_day(db, user, day)
    db.delete(load_item(db, user, item_id, revision))
    commit(db)
    return Response(status_code=204)
