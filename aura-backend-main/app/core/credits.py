"""
Credit management utilities
"""
from sqlmodel import Session, select
from app.models.user import User
from app.models.credit_transaction import CreditTransaction, TransactionType
from app.models.job import Job, CreditState, ErrorCategory
import uuid
from typing import Optional

# Define credit costs for each job type
CREDIT_COSTS = {
    "photo": 1,   # 1 credit per photo enhancement
    "video": 2,   # 2 credits per video generation
    "mux": 0      # Free - bundled with video generation
}

def get_user_balance(db: Session, user_id: uuid.UUID) -> int:
    """Get current credit balance for a user"""
    user = db.get(User, user_id)
    if not user:
        raise ValueError("User not found")
    return user.credits


def check_sufficient_credits(db: Session, user_id: uuid.UUID, job_type: str) -> bool:
    """Check if user has enough credits for a job"""
    balance = get_user_balance(db, user_id)
    cost = CREDIT_COSTS.get(job_type, 1)
    return balance >= cost


def deduct_credits(
    db: Session, 
    user_id: uuid.UUID, 
    job_id: uuid.UUID, 
    job_type: str,
    description: Optional[str] = None
) -> int:
    """
    Deduct credits for a job and create transaction record
    Returns new balance
    """
    user = db.get(User, user_id)
    if not user:
        raise ValueError("User not found")
    
    cost = CREDIT_COSTS.get(job_type, 1)
    
    if user.credits < cost:
        raise ValueError(f"Insufficient credits. Required: {cost}, Available: {user.credits}")
    
    # Deduct credits
    user.credits -= cost
    new_balance = user.credits
    
    # Create transaction record
    transaction = CreditTransaction(
        user_id=user_id,
        job_id=job_id,
        amount=-cost,
        type=TransactionType.DEDUCTION,
        balance_after=new_balance,
        description=description or f"{job_type} job creation"
    )
    
    db.add(transaction)
    db.add(user)
    db.commit()
    
    # Update job credit state
    job = db.get(Job, job_id)
    if job:
        job.credit_state = CreditState.DEDUCTED
        db.add(job)
        db.commit()
    
    return new_balance


def refund_credits(
    db: Session, 
    user_id: uuid.UUID, 
    job_id: uuid.UUID, 
    job_type: str,
    error_category: Optional[ErrorCategory] = None,
    description: Optional[str] = None
) -> int:
    """
    Refund credits for a failed job based on error category
    
    Refund Policy:
    - USER_ERROR: No refund (invalid input, user's fault)
    - SYSTEM_ERROR: Full refund (API failures, our fault)
    - QUALITY_ERROR: Full refund (output quality too low)
    - TIMEOUT_ERROR: Full refund (job took too long)
    - None/Unknown: Full refund (be generous when unsure)
    
    Returns new balance
    """
    # USER_ERROR means no refund (user provided bad input)
    if error_category == ErrorCategory.USER_ERROR:
        return get_user_balance(db, user_id)
    
    user = db.get(User, user_id)
    if not user:
        raise ValueError("User not found")
    
    cost = CREDIT_COSTS.get(job_type, 1)
    
    # Add credits back
    user.credits += cost
    new_balance = user.credits
    
    # Create transaction record
    transaction = CreditTransaction(
        user_id=user_id,
        job_id=job_id,
        amount=cost,
        type=TransactionType.REFUND,
        balance_after=new_balance,
        description=description or f"{job_type} job failed - refund"
    )
    
    db.add(transaction)
    db.add(user)
    db.commit()
    
    # Update job credit state
    job = db.get(Job, job_id)
    if job:
        job.credit_state = CreditState.REFUNDED
        db.add(job)
        db.commit()
    
    return new_balance


def get_transaction_history(
    db: Session, 
    user_id: uuid.UUID, 
    limit: int = 50,
    offset: int = 0
):
    """Get transaction history for a user"""
    statement = (
        select(CreditTransaction)
        .where(CreditTransaction.user_id == user_id)
        .order_by(CreditTransaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return db.exec(statement).all()
