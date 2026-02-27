import uuid
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import List, Optional
from sqlmodel import SQLModel, Field, Column, JSON, Index

# Timeout durations for each job type
JOB_TIMEOUTS = {
    "photo": 300,    # 5 minutes
    "video": 900,    # 15 minutes
    "mux": 120       # 2 minutes
}

class JobStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class JobType(str, Enum):
    PHOTO = "photo"    # For the initial 4 variants
    VIDEO = "video"    # For the 8-second reels
    MUX = "mux"        # For adding music

class CreditState(str, Enum):
    PENDING = "PENDING"        # Credits reserved but not yet deducted
    DEDUCTED = "DEDUCTED"      # Credits deducted when job starts processing
    REFUNDED = "REFUNDED"      # Credits refunded when job fails

class ErrorCategory(str, Enum):
    USER_ERROR = "USER_ERROR"          # Invalid input, no refund
    SYSTEM_ERROR = "SYSTEM_ERROR"      # API failures, timeouts, refund
    QUALITY_ERROR = "QUALITY_ERROR"    # Low quality output, refund after retry
    TIMEOUT_ERROR = "TIMEOUT_ERROR"    # Job exceeded time limit, refund

class Job(SQLModel, table=True):
    __tablename__ = "jobs"
    
    # Define composite indexes for common queries
    __table_args__ = (
        # Index for finding user's jobs sorted by date
        Index('idx_job_user_created', 'user_id', 'created_at'),
        # Index for finding user's completed jobs (studio history)
        Index('idx_job_user_status_created', 'user_id', 'status', 'created_at'),
        # Index for finding stuck jobs by monitor
        Index('idx_job_status_timeout', 'status', 'timeout_at'),
        # Index for finding jobs by type and status
        Index('idx_job_type_status', 'type', 'status'),
    )
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(index=True)
    
    # Track hierarchy
    # If this is a Video job created from a Photo job, store the Photo job ID here.
    parent_job_id: Optional[uuid.UUID] = Field(default=None, index=True)
    
    type: JobType = Field(index=True)  # Added index
    status: JobStatus = Field(default=JobStatus.PENDING, index=True)  # Added index
    
    prompt: Optional[str] = Field(default=None)
    style: Optional[str] = Field(default="default")
    
    # input_url will hold the "Source Photo" for PHOTO jobs
    # OR the "Selected Variant" for VIDEO jobs
    input_url: Optional[str] = Field(default=None)
    
    # For PHOTO jobs, this will store the variant URLs with metadata
    # Structure: [{"url": "...", "type": "image", "index": 0, "rank": 1, "duration": null}]
    output_urls: List[dict] = Field(default=[], sa_column=Column(JSON))
    
    # User-friendly error message when job fails
    error_message: Optional[str] = Field(default=None)
    error_category: Optional[ErrorCategory] = Field(default=None)
    
    # Credit transaction state
    credit_state: CreditState = Field(default=CreditState.PENDING)
    
    # Timeout tracking
    started_at: Optional[datetime] = Field(default=None)
    timeout_at: Optional[datetime] = Field(default=None, index=True)
    
    # Retry tracking
    retry_count: int = Field(default=0)
    max_retries: int = Field(default=2)
    last_retry_at: Optional[datetime] = Field(default=None)
    
    # Idempotency - prevents duplicate job creation
    idempotency_key: Optional[str] = Field(default=None, index=True, unique=True)
    
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True  # Added index for sorting
    )