from fastapi import APIRouter, Depends
from app.core.auth import get_current_user_id
from app.core.db import get_session
from app.models.user import User
from sqlmodel import Session, select
from app.schemas.response import success_response, error_response

router = APIRouter()

@router.get("")
async def get_user_info(
    session: Session = Depends(get_session),
    user_id: User = Depends(get_current_user_id)
):
    statement = select(User).where(User.id == user_id)
    user = session.exec(statement).first()

    return success_response(
        message="User info retrieved successfully",
        data={
            "id": user.id,
            "email": user.email,
            "credits": user.credits,
            "created_at": user.created_at,
        }
    )