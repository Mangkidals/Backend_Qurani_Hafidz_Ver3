# app/routers/session_router.py
"""
Session Management Router
HTTP endpoints for session start/stop
"""

import time
from fastapi import APIRouter

router = APIRouter(prefix="/live", tags=["Session"])


@router.post("/start/{surah_id}/{ayah}")
async def start_session(surah_id: int, ayah: int, request: dict):
    """Start new recitation session - compatible with Flutter frontend"""
    # Simple session ID tanpa prefix
    session_id = f"{abs(hash(str(request)))}_{int(time.time())}"
    
    # Note: The actual session is stored in ConnectionManager
    # This endpoint just generates the session ID
    
    return {
        "sessionId": session_id,
        "surah_id": surah_id,
        "ayah": ayah,
        "message": f"Session started for Surah {surah_id}, Ayah {ayah}"
    }
