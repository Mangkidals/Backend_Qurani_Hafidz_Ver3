# app/services/time_tracker.py
"""
Tarteel-Style Time Tracker
Track actual recitation time based on Voice Activity Detection (VAD)
Only counts time when user is actively speaking, not idle time
"""

import time
from typing import Dict


class TarteelStyleTimeTracker:
    """
    Track recitation time ONLY when voice is detected.
    Similar to how Tarteel tracks time - accurate to actual speaking time.
    """
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.recite_time_seconds = 0.0
        self.silence_time_seconds = 0.0
        self.last_chunk_time = None
        self.started_at = time.time()
        
        # Stats
        self.voice_chunks = 0
        self.silence_chunks = 0
        self.total_chunks = 0
    
    def on_audio_chunk(self, has_voice: bool, chunk_duration: float = 1.0):
        """
        Called for each audio chunk processed.
        
        Args:
            has_voice: Result from VAD (Voice Activity Detection)
            chunk_duration: Duration of chunk in seconds
        """
        self.total_chunks += 1
        
        if has_voice:
            self.recite_time_seconds += chunk_duration
            self.voice_chunks += 1
        else:
            self.silence_time_seconds += chunk_duration
            self.silence_chunks += 1
        
        self.last_chunk_time = time.time()
    
    def get_recite_time(self) -> float:
        """Return recitation time in seconds (Tarteel style)"""
        return self.recite_time_seconds
    
    def get_stats(self) -> dict:
        """Return detailed statistics"""
        total_audio_time = self.recite_time_seconds + self.silence_time_seconds
        wall_time = time.time() - self.started_at
        
        return {
            "recite_time_seconds": round(self.recite_time_seconds, 2),
            "recite_time_minutes": round(self.recite_time_seconds / 60, 2),
            "silence_time_seconds": round(self.silence_time_seconds, 2),
            "total_audio_time": round(total_audio_time, 2),
            "wall_time_seconds": round(wall_time, 2),
            "voice_percentage": round(
                (self.recite_time_seconds / max(total_audio_time, 1)) * 100, 1
            ),
            "voice_chunks": self.voice_chunks,
            "silence_chunks": self.silence_chunks,
            "total_chunks": self.total_chunks
        }


# Dictionary to store time trackers per session
tarteel_time_trackers: Dict[str, TarteelStyleTimeTracker] = {}


def get_or_create_time_tracker(session_id: str) -> TarteelStyleTimeTracker:
    """Get existing tracker or create new one for session"""
    if session_id not in tarteel_time_trackers:
        tarteel_time_trackers[session_id] = TarteelStyleTimeTracker(session_id)
    return tarteel_time_trackers[session_id]


def remove_time_tracker(session_id: str) -> None:
    """Remove tracker when session ends"""
    if session_id in tarteel_time_trackers:
        del tarteel_time_trackers[session_id]
