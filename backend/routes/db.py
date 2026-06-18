from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db

router = APIRouter(prefix="/db", tags=["database"])


@router.get("/health")
def database_health(db: Session = Depends(get_db)):
    try:
        result = db.execute(text("SELECT NOW()"))
        current_time = result.scalar()
        return {
            "status": "ok",
            "time": current_time.isoformat() if current_time else None,
        }
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        )
