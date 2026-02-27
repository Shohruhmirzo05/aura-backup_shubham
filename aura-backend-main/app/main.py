from fastapi import FastAPI
from fastapi.exceptions import HTTPException, RequestValidationError
from contextlib import asynccontextmanager
from app.api.v1 import auth, jobs, user
from app.core.db import init_db
from app.core.config import settings
from app.schemas.response import success_response
from app.core.exceptions import (
    http_exception_handler,
    validation_exception_handler,
    general_exception_handler
)
from app.workers.job_monitor import job_monitor

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    job_monitor.start()
    
    yield
    
    # Shutdown
    job_monitor.shutdown()

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    lifespan=lifespan
)

# Register exception handlers
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(jobs.router, prefix="/api/v1/jobs", tags=["Jobs"])
app.include_router(user.router, prefix="/api/v1/user", tags=["User"])

@app.get("/health")
def health_check():
    return success_response(
        message="Service is healthy",
        data={
            "status": "healthy", 
            "environment": settings.ENVIRONMENT,
            "test_mode": settings.TEST_FORCE_RETRY  # Show test flag status
        }
    )