"""
REST API Routes for Session Management
Provides endpoints for starting, pausing, resuming, and stopping recitation sessions
"""

from fastapi import APIRouter, HTTPException
from typing import Optional
import time

from ..core.redis_session_manager import RedisSessionManager
from ..redis_client import redis_client
from ..location_parser import LocationParser

router = APIRouter(prefix="/api/session", tags=["Sessions"])

# Initialize Redis session manager
redis_manager = RedisSessionManager(redis_client)


@router.post("/start")
async def start_session(request: dict):
    """
    Start new recitation session
    
    Request body:
    {
        "user_id": "user@email.com",
        "location": "1,1,0" or "1:1:0",
        "setoran": "surat" (optional),
        "ke": "1" (optional)
    }
    
    Returns:
    {
        "success": true,
        "session_id": "session_xxx",
        "location": "1:1:0"
    }
    """
    try:
        user_id = request.get("user_id")
        if not user_id:
            raise HTTPException(status_code=400, detail="user_id is required")
        
        # Parse location
        location_input = request.get("location", "1:1:0")
        location = LocationParser.parse(location_input)
        
        if not location:
            raise HTTPException(status_code=400, detail=f"Invalid location format: {location_input}")
        
        # Generate session ID
        session_id = f"session_{int(time.time())}_{hash(user_id)}"
        
        # Create session in Redis
        success = redis_manager.create_session(
            session_id=session_id,
            user_id=user_id,
            location=str(location),
            setoran=request.get("setoran", "surat"),
            ke=request.get("ke", str(location.surah))
        )
        
        if not success:
            return {
                "success": False,
                "message": "Redis not available, session will be saved to database only"
            }
        
        return {
            "success": True,
            "session_id": session_id,
            "location": str(location),
            "message": f"Session started at {location}"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start session: {str(e)}")


@router.get("/{session_id}")
async def get_session(session_id: str):
    """
    Get session details for resume functionality
    
    Returns:
    {
        "success": true,
        "session": {
            "id": "session_xxx",
            "user_id": "user@email.com",
            "location": "1:2:5",
            "benar_count": "45",
            "salah_count": "8",
            "total_words": "53",
            "status": "paused",
            ...
        },
        "words": [
            {"location": "1:1:0", "status": "benar"},
            {"location": "1:1:1", "status": "salah"},
            ...
        ],
        "result": {
            "benar": 45,
            "salah": 8,
            "total": 53,
            "accuracy": 84.91
        }
    }
    """
    try:
        # Get session metadata
        session = redis_manager.get_session(session_id)
        
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Get all word results
        words = redis_manager.get_word_results(session_id)
        
        # Calculate accuracy
        accuracy = redis_manager.get_accuracy(session_id)
        
        return {
            "success": True,
            "session": session,
            "words": words,
            "result": accuracy
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get session: {str(e)}")


@router.post("/{session_id}/pause")
async def pause_session(session_id: str):
    """
    Pause session (can be resumed later)
    
    Returns:
    {
        "success": true,
        "message": "Session paused"
    }
    """
    try:
        success = redis_manager.update_status(session_id, "paused")
        
        if not success:
            raise HTTPException(status_code=404, detail="Session not found or Redis unavailable")
        
        return {
            "success": True,
            "message": "Session paused"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to pause session: {str(e)}")


@router.post("/{session_id}/stop")
async def stop_session(session_id: str):
    """
    Stop session (completed, cannot be resumed)
    
    Returns:
    {
        "success": true,
        "message": "Session stopped"
    }
    """
    try:
        success = redis_manager.update_status(session_id, "stopped")
        
        if not success:
            raise HTTPException(status_code=404, detail="Session not found or Redis unavailable")
        
        return {
            "success": True,
            "message": "Session stopped"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop session: {str(e)}")


@router.delete("/{session_id}")
async def delete_session(session_id: str):
    """
    Delete session and all its data
    
    Returns:
    {
        "success": true,
        "message": "Session deleted"
    }
    """
    try:
        success = redis_manager.delete_session(session_id)
        
        if not success:
            raise HTTPException(status_code=404, detail="Session not found or Redis unavailable")
        
        return {
            "success": True,
            "message": "Session deleted"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")


@router.get("/user/{user_id}")
async def get_user_sessions(user_id: str, status: Optional[str] = None):
    """
    Get all sessions for a user (optionally filtered by status)
    
    Query params:
        status: Filter by status (active/paused/stopped)
    
    Returns:
    {
        "success": true,
        "sessions": [...],
        "count": 5
    }
    """
    try:
        # This would require scanning Redis or querying database
        # For now, return placeholder
        return {
            "success": False,
            "message": "User session listing not implemented yet. Use Supabase endpoint instead."
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get user sessions: {str(e)}")
