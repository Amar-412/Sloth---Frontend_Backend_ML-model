from fastapi import APIRouter

from services.embedding_service import embedding_health

router = APIRouter(tags=["system"])


@router.get("/")
async def root():
    return "Sloth backend is running"


@router.get("/health")
async def health_check():
    return {"status": "ok"}


@router.get("/health/embeddings")
async def embedding_health_check():
    status = embedding_health()
    return {
        "success": True,
        "model": status.get("model"),
        "ollama_connected": status.get("ollama_connected"),
    }
