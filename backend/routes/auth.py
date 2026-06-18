from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db
from models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


def _error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "error": message})


def _success(user: User) -> dict:
    created_at = user.created_at.isoformat() if user.created_at else None
    return {
        "success": True,
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "gender": user.gender,
            "profession": user.profession,
            "created_at": created_at,
        },
    }


@router.post("/register")
def register_user(payload: RegisterRequest, db: Session = Depends(get_db)):
    try:
        print("REGISTER HIT")
        print({"name": payload.name, "email": payload.email, "password": "[redacted]"})
        name = payload.name.strip()
        email = payload.email.strip().lower()
        password = payload.password

        if not name or not email or not password:
            return _error("All fields are required", status_code=400)

        existing_user = db.query(User).filter(User.email == email).first()
        if existing_user:
            return _error("Email already registered", status_code=409)

        user = User(name=name, email=email, password=password)
        db.add(user)

        db.commit()
        db.refresh(user)
        print("USER SAVED")
        return _success(user)
    except SQLAlchemyError as error:
        db.rollback()
        print(f"REGISTER ERROR: {error}")
        return _error("Internal server error", status_code=500)


@router.post("/login")
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    try:
        print("LOGIN HIT")
        print({"email": payload.email, "password": "[redacted]"})
        email = payload.email.strip().lower()
        password = payload.password

        if not email or not password:
            return _error("Email and password are required", status_code=400)

        user = db.query(User).filter(User.email == email).first()
        if not user or user.password != password:
            return _error("Invalid credentials", status_code=401)

        print("LOGIN SUCCESS")
        return _success(user)
    except SQLAlchemyError as error:
        print(f"LOGIN ERROR: {error}")
        return _error("Internal server error", status_code=500)
