"""
Core utilities for session management and status evaluation
"""

from .status_helper import (
    get_word_status,
    calculate_accuracy,
    get_status_color,
    status_to_frontend_enum,
    frontend_enum_to_status,
    STATUS_BENAR,
    STATUS_SALAH,
    DEFAULT_THRESHOLD,
    STATUS_MAP
)

try:
    from .redis_session_manager import RedisSessionManager
except ImportError:
    RedisSessionManager = None

__all__ = [
    "get_word_status",
    "calculate_accuracy",
    "get_status_color",
    "status_to_frontend_enum",
    "frontend_enum_to_status",
    "STATUS_BENAR",
    "STATUS_SALAH",
    "DEFAULT_THRESHOLD",
    "STATUS_MAP",
    "RedisSessionManager"
]
