from fastapi import APIRouter

from .auth import router as auth_router
from .chat import router as chat_router
from .db import router as db_router
from .health import router as health_router
from .analysis import router as analysis_router
from .file import router as file_router
from .upload import router as upload_router
from .user import router as user_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(db_router)
api_router.include_router(auth_router)
api_router.include_router(user_router)
api_router.include_router(upload_router)
api_router.include_router(chat_router)
api_router.include_router(analysis_router)
api_router.include_router(file_router)
