from datetime import datetime, timezone
from pydantic import EmailStr
from sqlmodel import SQLModel, Field
from typing import Optional
import uuid

class User(SQLModel, table=True):
    __tablename__ = "users"
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    apple_id: Optional[str] = Field(default=None, unique=True)
    google_id: Optional[str] = Field(default=None, unique=True)
    email: EmailStr = Field(unique=True, index=True)
    credits: int = Field(default=10)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True  # Added index
    )