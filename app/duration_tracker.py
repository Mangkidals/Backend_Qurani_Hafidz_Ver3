# app/duration_tracker.py
"""
Duration Tracker - Track and limit session duration per plan
"""

import time
from typing import Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum


class DurationLimitStatus(Enum):
    OK = "ok"
    WARNING = "warning"  # 3 minutes remaining
    EXCEEDED = "exceeded"


@dataclass
class DurationLimits:
    """Duration limits per plan (in seconds)"""
    FREE = 15 * 60  # 15 minutes
    PREMIUM = 999999 * 60  # Unlimited
    
    WARNING_THRESHOLD = 3 * 60  # Warn at 3 minutes remaining


class SessionDurationTracker:
    """Track duration for a specific session"""
    
    def __init__(self, session_id: str, user_plan: str = "free"):
        self.session_id = session_id
        self.user_plan = user_plan
        self.start_time: float = time.time()
        self.pause_time: Optional[float] = None
        self.total_paused_seconds: float = 0.0
        self.is_paused: bool = False
        self.warning_sent: bool = False
        self.limit_reached: bool = False
        
        # Set limit based on plan
        if user_plan == "premium":
            self.max_duration_seconds = DurationLimits.PREMIUM
        else:
            self.max_duration_seconds = DurationLimits.FREE
    
    def pause(self):
        """Pause the timer"""
        if not self.is_paused:
            self.pause_time = time.time()
            self.is_paused = True
    
    def resume(self):
        """Resume the timer"""
        if self.is_paused and self.pause_time:
            self.total_paused_seconds += time.time() - self.pause_time
            self.pause_time = None
            self.is_paused = False
    
    def get_elapsed_seconds(self) -> float:
        """Get actual elapsed time (excluding paused time)"""
        if self.is_paused and self.pause_time:
            # Currently paused - don't count time since pause
            return (self.pause_time - self.start_time) - self.total_paused_seconds
        else:
            return (time.time() - self.start_time) - self.total_paused_seconds
    
    def get_remaining_seconds(self) -> float:
        """Get remaining time before limit"""
        elapsed = self.get_elapsed_seconds()
        return max(0, self.max_duration_seconds - elapsed)
    
    def check_status(self) -> Dict[str, Any]:
        """Check current duration status"""
        elapsed = self.get_elapsed_seconds()
        remaining = self.get_remaining_seconds()
        
        # Determine status
        if remaining <= 0:
            status = DurationLimitStatus.EXCEEDED
            self.limit_reached = True
        elif remaining <= DurationLimits.WARNING_THRESHOLD:
            status = DurationLimitStatus.WARNING
        else:
            status = DurationLimitStatus.OK
        
        return {
            "status": status.value,
            "elapsed_seconds": int(elapsed),
            "remaining_seconds": int(remaining),
            "max_duration_seconds": self.max_duration_seconds,
            "elapsed_formatted": self._format_time(int(elapsed)),
            "remaining_formatted": self._format_time(int(remaining)),
            "plan": self.user_plan,
            "is_unlimited": self.user_plan == "premium",
            "limit_reached": self.limit_reached,
            "warning_sent": self.warning_sent
        }
    
    def should_send_warning(self) -> bool:
        """Check if warning should be sent (only once)"""
        if self.warning_sent:
            return False
        
        remaining = self.get_remaining_seconds()
        if remaining <= DurationLimits.WARNING_THRESHOLD and remaining > 0:
            self.warning_sent = True
            return True
        return False
    
    def is_limit_exceeded(self) -> bool:
        """Check if duration limit is exceeded"""
        return self.get_remaining_seconds() <= 0
    
    def _format_time(self, seconds: int) -> str:
        """Format seconds to mm:ss or hh:mm:ss"""
        if seconds < 0:
            seconds = 0
        
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        
        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes}:{secs:02d}"
    
    def get_stats(self) -> Dict[str, Any]:
        """Get full stats for session end"""
        elapsed = self.get_elapsed_seconds()
        return {
            "session_id": self.session_id,
            "duration_seconds": int(elapsed),
            "duration_formatted": self._format_time(int(elapsed)),
            "paused_seconds": int(self.total_paused_seconds),
            "plan": self.user_plan,
            "was_limited": self.limit_reached
        }


# Store active trackers
duration_trackers: Dict[str, SessionDurationTracker] = {}


def get_or_create_tracker(session_id: str, user_plan: str = "free") -> SessionDurationTracker:
    """Get existing tracker or create new one"""
    if session_id not in duration_trackers:
        duration_trackers[session_id] = SessionDurationTracker(session_id, user_plan)
    return duration_trackers[session_id]


def remove_tracker(session_id: str):
    """Remove tracker when session ends"""
    if session_id in duration_trackers:
        del duration_trackers[session_id]
