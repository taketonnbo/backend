from pydantic import BaseModel
from typing import List, Optional


class UserBase(BaseModel):
    username: str
    email: str


class UserCreate(UserBase):
    pass


class User(UserBase):
    id: int
    is_active: bool
    # calendars: List[Calendar] = [] # Avoid circular import for now or use forward ref

    class Config:
        from_attributes = True
