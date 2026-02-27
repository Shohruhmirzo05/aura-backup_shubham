import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlmodel import SQLModel, Field, Index

class TransactionType(str, Enum):
    DEDUCTION = "DEDUCTION"  # Credits deducted for job
    REFUND = "REFUND"        # Credits refunded on job failure
    PURCHASE = "PURCHASE"    # Credits purchased by user
    BONUS = "BONUS"          # Free credits given

class CreditTransaction(SQLModel, table=True):
    __tablename__ = "credit_transactions"
    
    # Index for querying user's transaction history sorted by date
    __table_args__ = (
        Index('idx_tx_user_created', 'user_id', 'created_at'),
    )
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(index=True)
    job_id: Optional[uuid.UUID] = Field(default=None, index=True)
    
    amount: int  # Positive for additions, negative for deductions
    type: TransactionType = Field(index=True)  # Added index
    balance_after: int  # User's balance after this transaction
    
    description: Optional[str] = Field(default=None)
    
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        index=True  # Added index for sorting
    )
