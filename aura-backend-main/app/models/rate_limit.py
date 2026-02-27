from datetime import datetime, timezone
from sqlmodel import SQLModel, Field, Index
from typing import Optional
import uuid

class RateLimitLog(SQLModel, table=True):
    """Track rate limit usage per user and IP address"""
    __tablename__ = "rate_limit_logs"
    
    # Composite indexes for rate limit queries
    __table_args__ = (
        Index('idx_ratelimit_user_endpoint_window', 'user_id', 'endpoint', 'window_start'),
        Index('idx_ratelimit_ip_endpoint_window', 'ip_address', 'endpoint', 'window_start'),
        Index('idx_ratelimit_created_cleanup', 'created_at'),  # For cleanup queries
    )
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: Optional[uuid.UUID] = Field(default=None, index=True)
    ip_address: Optional[str] = Field(default=None, index=True)
    endpoint: str = Field(index=True)  # e.g., "enhance-shot", "generate-reel"
    window_start: datetime = Field(index=True)  # Start of the rate limit window
    request_count: int = Field(default=1)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

class CreditSpendingLog(SQLModel, table=True):
    """Track daily credit spending per user for abuse detection"""
    __tablename__ = "credit_spending_logs"
    
    # Composite index for daily spending queries
    __table_args__ = (
        Index('idx_spending_user_date', 'user_id', 'date'),
        Index('idx_spending_created_cleanup', 'created_at'),  # For cleanup queries
    )
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(index=True)
    date: datetime = Field(index=True)  # Date (day level)
    credits_spent: int = Field(default=0)
    job_count: int = Field(default=0)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
