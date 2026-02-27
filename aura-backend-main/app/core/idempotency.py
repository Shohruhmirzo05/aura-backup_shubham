"""
Idempotency service to prevent duplicate job creation
"""
from datetime import datetime, timezone, timedelta
from sqlmodel import Session, select
from app.models.job import Job
from typing import Optional
import uuid


class IdempotencyService:
    """
    Prevents duplicate job creation by checking idempotency keys.
    If a request with the same idempotency key arrives, return the existing job.
    """
    
    # Idempotency keys expire after 24 hours
    EXPIRATION_HOURS = 24
    
    @staticmethod
    def check_existing_job(
        db: Session, 
        idempotency_key: Optional[str], 
        user_id: uuid.UUID
    ) -> Optional[Job]:
        """
        Check if a job with this idempotency key already exists.
        Returns existing job if found, None otherwise.
        
        Args:
            db: Database session
            idempotency_key: Client-provided unique key
            user_id: User making the request
            
        Returns:
            Existing Job if duplicate detected, None if new request
        """
        if not idempotency_key:
            return None
        
        # Look for existing job with this key from the same user
        statement = select(Job).where(
            Job.idempotency_key == idempotency_key,
            Job.user_id == user_id
        )
        existing_job = db.exec(statement).first()
        
        if not existing_job:
            return None
        
        # Check if job is expired (older than 24 hours)
        expiration_time = datetime.now(timezone.utc) - timedelta(hours=IdempotencyService.EXPIRATION_HOURS)
        
        # Ensure created_at is timezone-aware for comparison
        job_created_at = existing_job.created_at
        if job_created_at.tzinfo is None:
            job_created_at = job_created_at.replace(tzinfo=timezone.utc)
        
        if job_created_at < expiration_time:
            # Expired - allow new job creation
            return None
        
        # Valid existing job found
        return existing_job
    
    @staticmethod
    def generate_key() -> str:
        """
        Generate a new idempotency key.
        Useful for server-side retry logic.
        """
        return str(uuid.uuid4())
