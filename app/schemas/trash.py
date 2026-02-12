from pydantic import BaseModel
from datetime import date
from typing import List, Optional


class TrashScheduleBase(BaseModel):
    trash_type: str
    collection_date: date
    calendar_id: Optional[int] = None


class TrashScheduleCreate(TrashScheduleBase):
    pass


class TrashSchedule(TrashScheduleBase):
    id: int
    calendar_id: Optional[int] = None

    class Config:
        from_attributes = True
