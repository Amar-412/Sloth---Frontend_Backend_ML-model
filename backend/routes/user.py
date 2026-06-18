from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db
from models import User

router = APIRouter(prefix="/user", tags=["user"])


class ProfileUpdateRequest(BaseModel):
    name: str
    gender: Optional[str] = None
    profession: Optional[str] = None


def _get_user(db: Session, user_id: Optional[int], email: Optional[str]) -> User:
    if user_id is not None:
        user = db.query(User).filter(User.id == user_id).first()
    elif email:
        user = db.query(User).filter(User.email == email.lower()).first()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="user_id or email is required",
        )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user


@router.get("/profile")
def get_profile(
    user_id: Optional[int] = None,
    email: Optional[str] = None,
    db: Session = Depends(get_db),
):
    user = _get_user(db, user_id, email)
    return {
        "name": user.name,
        "email": user.email,
        "gender": user.gender,
        "profession": user.profession,
    }


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    user_id: Optional[int] = None,
    email: Optional[str] = None,
    db: Session = Depends(get_db),
):
    user = _get_user(db, user_id, email)
    name = payload.name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Name is required",
        )

    user.name = name
    user.gender = payload.gender
    user.profession = payload.profession

    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update profile",
        )

    return {
        "name": user.name,
        "email": user.email,
        "gender": user.gender,
        "profession": user.profession,
    }
