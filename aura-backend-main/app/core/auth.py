"""Authentication utilities for JWT token validation"""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from app.core.config import settings
import uuid

security = HTTPBearer()


async def get_current_user_id(credentials: HTTPAuthorizationCredentials = Depends(security)) -> uuid.UUID:
    """Extract and validate JWT token from Authorization header"""
    token = credentials.credentials  # This is the token without "Bearer "
    try:
        payload = jwt.decode(
            token, 
            settings.SECRET_KEY, 
            algorithms=[settings.ALGORITHM]
        )
        user_id_str: str = payload.get("sub")
        if user_id_str is None:
            raise HTTPException(status_code=401, detail="Token missing user ID")
        return uuid.UUID(user_id_str)
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid user ID format")
