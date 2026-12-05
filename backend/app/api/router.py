from fastapi import APIRouter

from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.repositories import router as repositories_router
from app.api.search import router as search_router
from app.api.stats import router as stats_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(repositories_router, tags=["repositories"])
api_router.include_router(search_router, tags=["search"])
api_router.include_router(chat_router, tags=["chat"])
api_router.include_router(stats_router, tags=["stats"])
