from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select
from app.models.user import User
from app.core.db import get_session
from app.core.config import settings
from pydantic import BaseModel, EmailStr
from typing import Optional
from app.services.social_auth import verify_apple_id_token, create_access_token, create_refresh_token
from app.schemas.response import success_response, error_response
import uuid
from jose import jwt

router = APIRouter()

class SocialAuthRequest(BaseModel):
    token: str
    provider: str # "apple" or "google"

@router.post("/login")
async def social_auth(request: SocialAuthRequest, session: Session = Depends(get_session)):
    # 1. Verify token
    if request.provider == "apple":
        payload = await verify_apple_id_token(request.token)
        apple_id = payload.get("sub")
        email = payload.get("email") # Might be None for returning users
    else:
        raise HTTPException(status_code=400, detail="Google not implemented yet")

    # 2. Check if user exists by apple_id (THIS IS THE PRIMARY KEY FOR AUTH)
    statement = select(User).where(User.apple_id == apple_id)
    user = session.exec(statement).first()

    if not user:
        # If the user doesn't exist, we MUST have an email to create them
        if not email:
            raise HTTPException(
                status_code=400, 
                detail="Email required for registration. Try revoking app access in Apple settings to re-share email."
            )

        # Check by email to link existing accounts (e.g., if they used Google before)
        email_stmt = select(User).where(User.email == email)
        user = session.exec(email_stmt).first()
        
        if user:
            user.apple_id = apple_id 
        else:
            # new user
            user = User(email=email, apple_id=apple_id, credits=500)
        
        session.add(user)
        session.commit()
        session.refresh(user)

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return success_response(
        message="Login successful",
        data={
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": {
                "id": user.id,
                "email": user.email,
                "credits": user.credits
            }
        }
    )


@router.get("/dev/test-token")
async def get_test_token(session: Session = Depends(get_session)):
    """
    DEV ONLY: Generate a test user and return a valid JWT token
    Use this token in Swagger's "Authorize" button
    """
    if settings.ENVIRONMENT != "development":
        raise HTTPException(status_code=404, detail="Not found")
    
    # Create or get test user
    test_email = "test@example.com"
    statement = select(User).where(User.email == test_email)
    user = session.exec(statement).first()
    
    if not user:
        user = User(
            id=uuid.uuid4(),
            email=test_email,
            credits=100,  # Give lots of credits for testing
            apple_id="test-apple-id"
        )
        session.add(user)
        session.commit()
        session.refresh(user)
    
    # Generate token
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})
    
    return success_response(
        message="Test token generated (DEV ONLY)",
        data={
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": {
                "id": str(user.id),
                "email": user.email,
                "credits": user.credits
            }
        }
    )



@router.post("/refresh")
async def refresh_access_token(refresh_token: str, session: Session = Depends(get_session)):
    """Exchange refresh token for new access token"""
    try:
        payload = jwt.decode(refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        
        user_id = payload.get("sub")
        new_access_token = create_access_token(data={"sub": str(user_id)})
        
        return success_response(
            message="Token refreshed successfully",
            data={
                "access_token": new_access_token
            }
        )

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Refresh token expired")