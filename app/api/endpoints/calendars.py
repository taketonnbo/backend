from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from backend.app.core.database import SessionLocal
from backend.app.models.calendar import Calendar
from backend.app.models.user import User
from backend.app.models.trash import TrashSchedule
from backend.app.schemas import calendar as schemas
from backend.app.schemas import trash as trash_schemas

router = APIRouter()


# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Helper to get default user
def get_default_user(db: Session):
    user = db.query(User).filter(User.username == "default_user").first()
    if not user:
        # Create if not exists (should be handled elsewhere but for safety)
        user = User(username="default_user", email="default@example.com")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@router.get("/", response_model=List[schemas.Calendar])
def read_calendars(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    user = get_default_user(db)
    calendars = (
        db.query(Calendar)
        .filter(Calendar.user_id == user.id)
        .offset(skip)
        .limit(limit)
        .all()
    )
    return calendars


@router.post("/", response_model=schemas.Calendar)
def create_calendar(calendar: schemas.CalendarCreate, db: Session = Depends(get_db)):
    user = get_default_user(db)
    db_calendar = Calendar(name=calendar.name, user_id=user.id)
    db.add(db_calendar)
    db.commit()
    db.refresh(db_calendar)
    return db_calendar


@router.get("/{calendar_id}", response_model=schemas.Calendar)
def read_calendar(calendar_id: int, db: Session = Depends(get_db)):
    db_calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()
    if db_calendar is None:
        raise HTTPException(status_code=404, detail="Calendar not found")
    return db_calendar


@router.get(
    "/{calendar_id}/schedules", response_model=List[trash_schemas.TrashSchedule]
)
def read_calendar_schedules(calendar_id: int, db: Session = Depends(get_db)):
    # Verify calendar exists
    read_calendar(calendar_id, db)
    return (
        db.query(TrashSchedule).filter(TrashSchedule.calendar_id == calendar_id).all()
    )


@router.put("/{calendar_id}", response_model=schemas.Calendar)
def update_calendar(
    calendar_id: int, calendar: schemas.CalendarCreate, db: Session = Depends(get_db)
):
    db_calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()
    if db_calendar is None:
        raise HTTPException(status_code=404, detail="Calendar not found")

    db_calendar.name = calendar.name
    db.commit()
    db.refresh(db_calendar)
    return db_calendar


@router.delete("/{calendar_id}", response_model=schemas.Calendar)
def delete_calendar(calendar_id: int, db: Session = Depends(get_db)):
    db_calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()
    if db_calendar is None:
        raise HTTPException(status_code=404, detail="Calendar not found")

    # Cascade delete schedules is not set up in models, so manual delete or rely on DB
    # For now manual delete of schedules
    db.query(TrashSchedule).filter(TrashSchedule.calendar_id == calendar_id).delete()

    db.delete(db_calendar)
    db.commit()
    return db_calendar
