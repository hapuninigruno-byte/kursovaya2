from datetime import datetime
from typing import Optional, List
from sqlmodel import Field, SQLModel, Relationship

class Group(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    lessons: List["Lesson"] = Relationship(back_populates="group")

class Lesson(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    subject: str
    teacher: str
    room: str
    lesson_number: int
    day_of_week: int
    lesson_date: str # Формат: ГГГГ-ММ-ДД
    group_id: int = Field(foreign_key="group.id")
    group: Group = Relationship(back_populates="lessons")

class ScheduleChange(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    group_id: int
    new_subject: Optional[str] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class Holiday(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    date: str  # Формат: ГГГГ-ММ-ДД
