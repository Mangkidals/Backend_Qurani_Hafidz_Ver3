"""
API endpoints for word results
"""
from fastapi import APIRouter, HTTPException
from typing import Optional
from ..utils.results_helper import (
    get_word_results,
    calculate_statistics,
    get_ayah_statistics,
    get_mistakes,
    export_results_to_dict
)

router = APIRouter(prefix="/api/results", tags=["results"])


# This will be set by main.py
redis_client = None


def set_redis_client(client):
    """Set Redis client for this module"""
    global redis_client
    redis_client = client


@router.get("/{session_id}/{surah}")
async def get_session_results(session_id: str, surah: int):
    """
    Get all word results for a session/surah
    
    Returns JSON with structure:
    {
        "session_id": "1764129034",
        "surah": 2,
        "results": {
            "1:0": {"text": "الٓمٓ", "status": "benar", "similarity": 1.00},
            "1:1": {"text": "١", "status": "salah", "similarity": 0.00},
            ...
        },
        "statistics": {
            "total_words": 50,
            "benar": 35,
            "salah": 15,
            "accuracy": 70.0,
            "avg_similarity": 0.85
        },
        "ayah_statistics": {
            "1": {"total": 4, "benar": 3, "salah": 1, "accuracy": 75.0},
            "2": {"total": 8, "benar": 6, "salah": 2, "accuracy": 75.0}
        },
        "mistakes": {
            "1:1": {"text": "١", "status": "salah", "similarity": 0.00},
            "2:4": {"text": "فِيهِ", "status": "salah", "similarity": 0.45}
        }
    }
    """
    if not redis_client or not redis_client.is_available():
        raise HTTPException(status_code=503, detail="Redis not available")
    
    try:
        data = export_results_to_dict(redis_client, session_id, surah)
        
        if not data["results"]:
            raise HTTPException(status_code=404, detail="No results found for this session")
        
        return data
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving results: {str(e)}")


@router.get("/{session_id}/{surah}/statistics")
async def get_statistics(session_id: str, surah: int):
    """
    Get statistics only (no word-by-word results)
    
    Returns:
    {
        "total_words": 50,
        "benar": 35,
        "salah": 15,
        "accuracy": 70.0,
        "avg_similarity": 0.85
    }
    """
    if not redis_client or not redis_client.is_available():
        raise HTTPException(status_code=503, detail="Redis not available")
    
    try:
        results = get_word_results(redis_client, session_id, surah)
        
        if not results:
            raise HTTPException(status_code=404, detail="No results found")
        
        stats = calculate_statistics(results)
        return stats
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error calculating statistics: {str(e)}")


@router.get("/{session_id}/{surah}/mistakes")
async def get_mistakes_only(session_id: str, surah: int):
    """
    Get only words with mistakes (status = "salah")
    
    Returns:
    {
        "session_id": "1764129034",
        "surah": 2,
        "mistakes": {
            "1:1": {"text": "١", "status": "salah", "similarity": 0.00},
            "2:4": {"text": "فِيهِ", "status": "salah", "similarity": 0.45}
        },
        "total_mistakes": 2
    }
    """
    if not redis_client or not redis_client.is_available():
        raise HTTPException(status_code=503, detail="Redis not available")
    
    try:
        results = get_word_results(redis_client, session_id, surah)
        
        if not results:
            raise HTTPException(status_code=404, detail="No results found")
        
        mistakes = get_mistakes(results)
        
        return {
            "session_id": session_id,
            "surah": surah,
            "mistakes": mistakes,
            "total_mistakes": len(mistakes)
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving mistakes: {str(e)}")


@router.get("/{session_id}/{surah}/ayah/{ayah}")
async def get_ayah_results(session_id: str, surah: int, ayah: int):
    """
    Get results for specific ayah only
    
    Returns:
    {
        "session_id": "1764129034",
        "surah": 2,
        "ayah": 1,
        "results": {
            "1:0": {"text": "الٓمٓ", "status": "benar", "similarity": 1.00},
            "1:1": {"text": "١", "status": "salah", "similarity": 0.00}
        },
        "statistics": {
            "total": 2,
            "benar": 1,
            "salah": 1,
            "accuracy": 50.0
        }
    }
    """
    if not redis_client or not redis_client.is_available():
        raise HTTPException(status_code=503, detail="Redis not available")
    
    try:
        from ..utils.results_helper import get_ayah_results
        
        results = get_ayah_results(redis_client, session_id, surah, ayah)
        
        if not results:
            raise HTTPException(status_code=404, detail=f"No results found for ayah {ayah}")
        
        stats = calculate_statistics(results)
        
        return {
            "session_id": session_id,
            "surah": surah,
            "ayah": ayah,
            "results": results,
            "statistics": stats
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving ayah results: {str(e)}")
