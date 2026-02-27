import httpx
from jose import jwt
from fastapi import HTTPException, status
from app.core.config import settings
from datetime import datetime, timedelta, timezone
from jose import jwt

APPLE_PUBLIC_KEY_URL = "https://appleid.apple.com/auth/keys"

async def verify_apple_id_token(token: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.get(APPLE_PUBLIC_KEY_URL)
        apple_keys = response.json().get("keys", [])

    # 1. Get the 'kid' (Key ID) from the token header
    unverified_header = jwt.get_unverified_header(token)
    kid = unverified_header.get("kid")
    
    # 2. Find the matching public key from Apple's list
    key_data = next((k for k in apple_keys if k["kid"] == kid), None)
    if not key_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, 
            detail="Invalid Apple Key ID"
        )

    # 3. Decode and verify the signature, expiration, and audience
    try:
        payload = jwt.decode(
            token,
            key_data,
            algorithms=["RS256"],
            audience=settings.APPLE_CLIENT_ID, 
            issuer="https://appleid.apple.com"
        )
        return payload
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token verification failed: {str(e)}"
        )
        
        
        
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)