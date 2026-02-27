from datetime import datetime, timezone, timedelta
from sqlmodel import Session, select
from app.models.rate_limit import RateLimitLog, CreditSpendingLog
from app.core.config import settings
from app.core.exceptions import RateLimitExceeded
from typing import Optional
import uuid


class RateLimitService:
    """Service for managing rate limits and abuse protection"""
    
    @staticmethod
    def check_user_rate_limit(
        db: Session,
        user_id: uuid.UUID,
        endpoint: str
    ) -> None:
        """
        Check if user has exceeded rate limit for job creation
        
        Args:
            db: Database session
            user_id: User UUID
            endpoint: Endpoint name (e.g., "enhance-shot")
            
        Raises:
            RateLimitExceeded: If user has exceeded rate limit
        """
        window_start = datetime.now(timezone.utc) - timedelta(
            minutes=settings.RATE_LIMIT_WINDOW_MINUTES
        )
        
        # Get or create rate limit log
        stmt = select(RateLimitLog).where(
            RateLimitLog.user_id == user_id,
            RateLimitLog.endpoint == endpoint,
            RateLimitLog.window_start >= window_start
        )
        result = db.exec(stmt).first()
        
        if result:
            if result.request_count >= settings.RATE_LIMIT_JOBS_PER_HOUR:
                # Ensure window_start has timezone info
                window_start_tz = result.window_start.replace(tzinfo=timezone.utc) if result.window_start.tzinfo is None else result.window_start
                
                time_remaining = (
                    window_start_tz + 
                    timedelta(minutes=settings.RATE_LIMIT_WINDOW_MINUTES) - 
                    datetime.now(timezone.utc)
                )
                minutes_remaining = int(time_remaining.total_seconds() / 60) + 1
                
                raise RateLimitExceeded(
                    f"Rate limit exceeded. You can create {settings.RATE_LIMIT_JOBS_PER_HOUR} "
                    f"jobs per hour. Try again in {minutes_remaining} minutes."
                )
            
            # Increment count
            result.request_count += 1
            result.updated_at = datetime.now(timezone.utc)
            db.add(result)
        else:
            # Create new log entry
            new_log = RateLimitLog(
                user_id=user_id,
                endpoint=endpoint,
                window_start=datetime.now(timezone.utc),
                request_count=1
            )
            db.add(new_log)
        
        db.commit()
    
    @staticmethod
    def check_ip_rate_limit(
        db: Session,
        ip_address: str,
        endpoint: str
    ) -> None:
        """
        Check if IP address has exceeded rate limit
        
        Args:
            db: Database session
            ip_address: Client IP address
            endpoint: Endpoint name
            
        Raises:
            RateLimitExceeded: If IP has exceeded rate limit
        """
        window_start = datetime.now(timezone.utc) - timedelta(
            minutes=settings.RATE_LIMIT_WINDOW_MINUTES
        )
        
        stmt = select(RateLimitLog).where(
            RateLimitLog.ip_address == ip_address,
            RateLimitLog.endpoint == endpoint,
            RateLimitLog.window_start >= window_start
        )
        result = db.exec(stmt).first()
        
        if result:
            if result.request_count >= settings.RATE_LIMIT_JOBS_PER_IP_HOUR:
                # Ensure window_start has timezone info
                window_start_tz = result.window_start.replace(tzinfo=timezone.utc) if result.window_start.tzinfo is None else result.window_start
                
                time_remaining = (
                    window_start_tz + 
                    timedelta(minutes=settings.RATE_LIMIT_WINDOW_MINUTES) - 
                    datetime.now(timezone.utc)
                )
                minutes_remaining = int(time_remaining.total_seconds() / 60) + 1
                
                raise RateLimitExceeded(
                    f"Too many requests from this IP address. "
                    f"Try again in {minutes_remaining} minutes."
                )
            
            result.request_count += 1
            result.updated_at = datetime.now(timezone.utc)
            db.add(result)
        else:
            new_log = RateLimitLog(
                ip_address=ip_address,
                endpoint=endpoint,
                window_start=datetime.now(timezone.utc),
                request_count=1
            )
            db.add(new_log)
        
        db.commit()
    
    @staticmethod
    def check_daily_credit_limit(
        db: Session,
        user_id: uuid.UUID,
        credits_to_spend: int
    ) -> None:
        """
        Check if user has exceeded daily credit spending limit
        
        Args:
            db: Database session
            user_id: User UUID
            credits_to_spend: Credits about to be spent
            
        Raises:
            RateLimitExceeded: If user would exceed daily limit
        """
        today = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        
        stmt = select(CreditSpendingLog).where(
            CreditSpendingLog.user_id == user_id,
            CreditSpendingLog.date >= today
        )
        result = db.exec(stmt).first()
        
        current_spending = result.credits_spent if result else 0
        
        if current_spending + credits_to_spend > settings.DAILY_CREDIT_SPENDING_LIMIT:
            remaining = settings.DAILY_CREDIT_SPENDING_LIMIT - current_spending
            raise RateLimitExceeded(
                f"Daily credit limit exceeded. You have {remaining} credits "
                f"remaining today. Limit resets at midnight UTC."
            )
    
    @staticmethod
    def record_credit_spending(
        db: Session,
        user_id: uuid.UUID,
        credits_spent: int
    ) -> None:
        """
        Record credit spending for daily limit tracking
        
        Args:
            db: Database session
            user_id: User UUID
            credits_spent: Credits spent on this job
        """
        today = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        
        stmt = select(CreditSpendingLog).where(
            CreditSpendingLog.user_id == user_id,
            CreditSpendingLog.date >= today
        )
        result = db.exec(stmt).first()
        
        if result:
            result.credits_spent += credits_spent
            result.job_count += 1
            result.updated_at = datetime.now(timezone.utc)
            db.add(result)
        else:
            new_log = CreditSpendingLog(
                user_id=user_id,
                date=today,
                credits_spent=credits_spent,
                job_count=1
            )
            db.add(new_log)
        
        db.commit()
    
    @staticmethod
    def cleanup_old_logs(db: Session, days: int = 7) -> None:
        """
        Clean up old rate limit logs
        
        Args:
            db: Database session
            days: Number of days to keep logs
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        
        # Delete old rate limit logs
        stmt = select(RateLimitLog).where(RateLimitLog.created_at < cutoff)
        old_logs = db.exec(stmt).all()
        for log in old_logs:
            db.delete(log)
        
        # Delete old credit spending logs
        stmt = select(CreditSpendingLog).where(CreditSpendingLog.created_at < cutoff)
        old_logs = db.exec(stmt).all()
        for log in old_logs:
            db.delete(log)
        
        db.commit()
