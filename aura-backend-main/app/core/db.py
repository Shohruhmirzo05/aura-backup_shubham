from sqlmodel import create_engine, Session, SQLModel
from app.core.config import settings

# Import models to ensure they're registered before creating tables
from app.models.user import User
from app.models.job import Job
from app.models.credit_transaction import CreditTransaction
from app.models.rate_limit import RateLimitLog, CreditSpendingLog

# engine handles the persistent connection to the DB
engine = create_engine(
    settings.DATABASE_URL, 
    echo=True if settings.ENVIRONMENT == "development" else False
)

def init_db():
    # Milestone 1: Auto-create tables for User and Job models
    SQLModel.metadata.create_all(engine)

def get_session():
    # Dependency used in API routes to get a database session
    with Session(engine) as session:
        yield session