from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime, timezone


class User(SQLModel, table = True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str= Field(unique=True, index=True, nullable=False)
    full_name: str
    phone: Optional[str]=None
    hashed_password: str= Field(nullable=False)
    role: str= Field(default ="customer") # this is for cutomers or admin
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

