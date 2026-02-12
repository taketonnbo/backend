from sqlalchemy import Column, Integer, String, Date, ForeignKey
from sqlalchemy.orm import relationship
from backend.app.core.database import Base


class TrashSchedule(Base):
    __tablename__ = "trash_schedules"

    id = Column(Integer, primary_key=True, index=True)
    trash_type = Column(String, index=True)
    collection_date = Column(Date)
    calendar_id = Column(Integer, ForeignKey("calendars.id"))

    calendar = relationship("Calendar", back_populates="schedules")
