from pydantic import BaseModel
from typing import List, Optional


class CalendarBase(BaseModel):
    name: str


class CalendarCreate(CalendarBase):
    pass


class Calendar(CalendarBase):
    id: int
    user_id: int

    class Config:
        from_attributes = True
