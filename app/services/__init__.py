# app/services/__init__.py
"""
Services module for Qurani Backend
Contains business logic separated from routes
"""

from .time_tracker import TarteelStyleTimeTracker, tarteel_time_trackers
from .recitation_service import (
    init_recitation_status,
    update_recitation_status,
    get_recitation_status,
    status_string_to_code,
    status_code_to_string,
    recitation_to_word_status_map,
    word_status_map_to_recitation,
    calculate_stats_from_recitation,
)
from .session_service import (
    save_session_metadata,
    get_session_metadata,
    update_word_status,
    update_session_stats,
    update_session_location,
    load_quran_for_session,
)

__all__ = [
    # Time Tracker
    "TarteelStyleTimeTracker",
    "tarteel_time_trackers",
    # Recitation
    "init_recitation_status",
    "update_recitation_status",
    "get_recitation_status",
    "status_string_to_code",
    "status_code_to_string",
    "recitation_to_word_status_map",
    "word_status_map_to_recitation",
    "calculate_stats_from_recitation",
    # Session
    "save_session_metadata",
    "get_session_metadata",
    "update_word_status",
    "update_session_stats",
    "update_session_location",
    "load_quran_for_session",
]
