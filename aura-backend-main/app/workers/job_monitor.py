"""
Job Monitoring Worker
Scans for stuck/timed-out jobs and handles cleanup
"""
import asyncio
from datetime import datetime, timezone
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlmodel import Session, select
from app.models.job import Job, JobStatus, ErrorCategory
from app.core.db import engine
from app.core.credits import refund_credits


class JobMonitorWorker:
    """Background worker to monitor and recover stuck jobs"""
    
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.is_running = False
    
    def start(self):
        """Start the job monitoring worker"""
        if self.is_running:
            print("JobMonitorWorker is already running")
            return
        
        # Schedule the stuck job check every 60 seconds
        self.scheduler.add_job(
            self.check_stuck_jobs,
            'interval',
            seconds=60,
            id='check_stuck_jobs',
            max_instances=1,  # Prevent overlapping runs
            coalesce=True     # Skip missed runs if previous is still running
        )
        
        self.scheduler.start()
        self.is_running = True
        print("JobMonitorWorker started - checking for stuck jobs every 60 seconds")
    
    def shutdown(self):
        """Gracefully shutdown the worker"""
        if not self.is_running:
            return
        
        self.scheduler.shutdown(wait=True)
        self.is_running = False
        print("JobMonitorWorker shutdown complete")
    
    async def check_stuck_jobs(self):
        """
        Find and recover stuck jobs that have exceeded their timeout.
        Jobs in PROCESSING state past their timeout_at are marked as FAILED
        and credits are refunded.
        """
        try:
            with Session(engine) as db:
                now = datetime.now(timezone.utc)
                
                # Find jobs that are:
                # 1. In PROCESSING state
                # 2. Past their timeout deadline
                statement = select(Job).where(
                    Job.status == JobStatus.PROCESSING,
                    Job.timeout_at.isnot(None),  # type: ignore
                    Job.timeout_at < now  # type: ignore
                )
                
                stuck_jobs = db.exec(statement).all()
                
                if not stuck_jobs:
                    return
                
                print(f"Found {len(stuck_jobs)} stuck jobs - initiating recovery...")
                
                for job in stuck_jobs:
                    await self._recover_stuck_job(db, job)
                
                print(f"Successfully recovered {len(stuck_jobs)} stuck jobs")
                
        except Exception as e:
            print(f"Error in check_stuck_jobs: {e}")
    
    async def _recover_stuck_job(self, db: Session, job: Job):
        """
        Recover a single stuck job by:
        1. Marking it as FAILED
        2. Setting appropriate error message
        3. Refunding credits
        """
        try:
            job.status = JobStatus.FAILED
            job.error_message = "Job timed out. Please try again."
            job.error_category = ErrorCategory.TIMEOUT_ERROR
            
            # Refund credits if they were deducted
            if job.credit_state.value == "DEDUCTED":
                try:
                    refund_credits(
                        db,
                        job.user_id,
                        job.id,
                        job.type.value,
                        error_category=ErrorCategory.TIMEOUT_ERROR,
                        description=f"Job timeout - exceeded time limit"
                    )
                    print(f"✓ Job {job.id} timed out - marked as FAILED and refunded")
                except Exception as refund_error:
                    print(f"✗ Failed to refund credits for job {job.id}: {refund_error}")
            else:
                print(f"✓ Job {job.id} timed out - marked as FAILED (no refund needed)")
            
            db.add(job)
            db.commit()
            
        except Exception as e:
            print(f"Error recovering stuck job {job.id}: {e}")
            db.rollback()


# Global instance
job_monitor = JobMonitorWorker()
