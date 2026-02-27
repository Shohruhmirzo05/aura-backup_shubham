from fastapi import Request, Depends
from sqlmodel import Session
from app.core.db import get_session
from app.core.rate_limit import RateLimitService
from app.core.auth import get_current_user_id
import uuid


async def rate_limit_dependency(
    request: Request,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_session)
):
    """
    Dependency for rate limiting job creation endpoints
    
    Checks both user-based and IP-based rate limits
    
    Args:
        request: FastAPI Request object
        user_id: Authenticated user ID (injected via get_current_user_id)
        db: Database session
        
    Raises:
        RateLimitExceeded: If rate limit is exceeded
    """
    # Get endpoint name from path
    endpoint = request.url.path.split("/")[-1]  # e.g., "enhance-shot"
    
    # Check user rate limit
    RateLimitService.check_user_rate_limit(db, user_id, endpoint)
    
    # Check IP rate limit
    client_ip = request.client.host if request.client else "unknown"
    RateLimitService.check_ip_rate_limit(db, client_ip, endpoint)
    
    return True


async def get_client_ip(request: Request) -> str:
    """
    Extract client IP address from request
    
    Handles X-Forwarded-For header for proxy/load balancer scenarios
    """
    if "x-forwarded-for" in request.headers:
        # Get first IP in the chain (original client IP)
        return request.headers["x-forwarded-for"].split(",")[0].strip()
    
    return request.client.host if request.client else "unknown"
