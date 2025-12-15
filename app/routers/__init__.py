# app/routers/__init__.py
"""
Routers module for Qurani Backend
Contains FastAPI route handlers
"""

from .session_router import router as session_router
from .websocket_router import router as websocket_router
from .health_router import router as health_router
from .recite_router import ReciteWebSocketHandler

__all__ = [
    "session_router",
    "websocket_router", 
    "health_router",
    "ReciteWebSocketHandler",
]
