"""
Helper functions for managing word results in Redis JSON format
"""
import json
from typing import Dict, List, Optional, Tuple


def get_word_results(redis_client, session_id: str, surah: int) -> Dict:
    """
    Get all word results for a session/surah
    
    Args:
        redis_client: Redis client instance
        session_id: Session ID
        surah: Surah number
        
    Returns:
        Dict with structure: {"ayah:word": {"text": ..., "status": ..., "similarity": ...}}
    """
    if not redis_client.is_available():
        return {}
    
    key = f"{session_id}-results:{surah}"
    json_data = redis_client.client.get(key)
    
    if not json_data:
        return {}
    
    return json.loads(json_data)


def save_word_result(
    redis_client,
    session_id: str,
    surah: int,
    ayah: int,
    word_index: int,
    text: str,
    transcribed: str,
    status: str,
    similarity: float
) -> bool:
    """
    Save single word result to JSON
    
    Args:
        redis_client: Redis client instance
        session_id: Session ID
        surah: Surah number
        ayah: Ayah number
        word_index: Word index (0-based)
        text: Expected word (Arabic)
        transcribed: Transcribed word
        status: "benar" or "salah"
        similarity: Similarity score (0.0-1.0)
        
    Returns:
        True if saved successfully
    """
    if not redis_client.is_available():
        return False
    
    try:
        # Get existing results
        results = get_word_results(redis_client, session_id, surah)
        
        # Update with new result
        location_key = f"{ayah}:{word_index}"
        results[location_key] = {
            "text": text,
            "transcribed": transcribed,
            "status": status,
            "similarity": round(similarity, 3)
        }
        
        # Save back to Redis
        key = f"{session_id}-results:{surah}"
        redis_client.client.set(
            key,
            json.dumps(results, ensure_ascii=False)
        )
        
        return True
    except Exception as e:
        print(f"❌ Error saving word result: {e}")
        return False


def get_ayah_results(redis_client, session_id: str, surah: int, ayah: int) -> Dict:
    """
    Get all word results for specific ayah
    
    Args:
        redis_client: Redis client instance
        session_id: Session ID
        surah: Surah number
        ayah: Ayah number
        
    Returns:
        Dict with results for specified ayah only
    """
    all_results = get_word_results(redis_client, session_id, surah)
    
    # Filter by ayah
    ayah_prefix = f"{ayah}:"
    return {
        k: v for k, v in all_results.items()
        if k.startswith(ayah_prefix)
    }


def calculate_statistics(results: Dict) -> Dict:
    """
    Calculate statistics from word results
    
    Args:
        results: Word results dict
        
    Returns:
        Dict with statistics: {
            "total_words": int,
            "benar": int,
            "salah": int,
            "accuracy": float (0-100),
            "avg_similarity": float (0-1)
        }
    """
    if not results:
        return {
            "total_words": 0,
            "benar": 0,
            "salah": 0,
            "accuracy": 0.0,
            "avg_similarity": 0.0
        }
    
    total_words = len(results)
    benar_count = sum(1 for v in results.values() if v["status"] == "benar")
    salah_count = total_words - benar_count
    accuracy = (benar_count / total_words) * 100 if total_words > 0 else 0.0
    
    # Calculate average similarity
    similarities = [v["similarity"] for v in results.values()]
    avg_similarity = sum(similarities) / len(similarities) if similarities else 0.0
    
    return {
        "total_words": total_words,
        "benar": benar_count,
        "salah": salah_count,
        "accuracy": round(accuracy, 2),
        "avg_similarity": round(avg_similarity, 3)
    }


def get_mistakes(results: Dict) -> Dict:
    """
    Get all words with status "salah"
    
    Args:
        results: Word results dict
        
    Returns:
        Dict with only mistakes
    """
    return {
        k: v for k, v in results.items()
        if v["status"] == "salah"
    }


def get_ayah_statistics(results: Dict) -> Dict[int, Dict]:
    """
    Calculate statistics per ayah
    
    Args:
        results: Word results dict
        
    Returns:
        Dict mapping ayah number to statistics
        {
            1: {"total": 4, "benar": 3, "salah": 1, "accuracy": 75.0},
            2: {"total": 8, "benar": 6, "salah": 2, "accuracy": 75.0},
            ...
        }
    """
    ayah_stats = {}
    
    for location, data in results.items():
        ayah = int(location.split(":")[0])
        
        if ayah not in ayah_stats:
            ayah_stats[ayah] = {"total": 0, "benar": 0, "salah": 0}
        
        ayah_stats[ayah]["total"] += 1
        if data["status"] == "benar":
            ayah_stats[ayah]["benar"] += 1
        else:
            ayah_stats[ayah]["salah"] += 1
    
    # Calculate accuracy for each ayah
    for ayah, stats in ayah_stats.items():
        stats["accuracy"] = round((stats["benar"] / stats["total"]) * 100, 2)
    
    return ayah_stats


def clear_results(redis_client, session_id: str, surah: int) -> bool:
    """
    Clear all word results for a session/surah
    
    Args:
        redis_client: Redis client instance
        session_id: Session ID
        surah: Surah number
        
    Returns:
        True if cleared successfully
    """
    if not redis_client.is_available():
        return False
    
    try:
        key = f"{session_id}-results:{surah}"
        redis_client.client.delete(key)
        return True
    except Exception as e:
        print(f"❌ Error clearing results: {e}")
        return False


def export_results_to_dict(redis_client, session_id: str, surah: int) -> Dict:
    """
    Export results with statistics for API response
    
    Args:
        redis_client: Redis client instance
        session_id: Session ID
        surah: Surah number
        
    Returns:
        Dict with results and statistics
    """
    results = get_word_results(redis_client, session_id, surah)
    stats = calculate_statistics(results)
    ayah_stats = get_ayah_statistics(results)
    mistakes = get_mistakes(results)
    
    return {
        "session_id": session_id,
        "surah": surah,
        "results": results,
        "statistics": stats,
        "ayah_statistics": ayah_stats,
        "mistakes": mistakes,
        "total_ayahs": len(ayah_stats)
    }
