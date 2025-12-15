# app/services/session_service.py
"""
Session Service
Manages session metadata and location tracking in Redis
"""

import json
import time
from typing import Dict, Optional

from ..redis_client import redis_client
from .constants import (
    SESSION_TTL,
    KEY_QURAN_DATA,
    KEY_SESSION_META,
)
from .recitation_service import (
    init_recitation_status,
    update_recitation_status,
    status_string_to_code,
)


async def load_quran_for_session(session_id: str, surah: int, text_aligner) -> dict:
    """
    Initialize Redis -q and -r keys for session tracking.
    OPTIMIZED: Use text_aligner.cache (pre-warmed) instead of Supabase fetch.
    """
    key = f"{session_id}{KEY_QURAN_DATA}"
    
    # Check Redis cache first (untuk session yang sudah ada)
    if redis_client.is_available():
        try:
            existing = redis_client.client.get(key)
            if existing:
                cached_data = json.loads(existing)
                if cached_data:
                    first_key = next(iter(cached_data.keys()), None)
                    if first_key:
                        cached_surah = int(first_key.split(":")[0])
                        if cached_surah == surah:
                            return cached_data
        except:
            pass
    
    # OPTIMIZED: Get from text_aligner.cache (INSTANT - no Supabase!)
    if surah in text_aligner.cache:
        verses = text_aligner.cache[surah]
        simplified_data = {}
        
        for verse in verses:
            ayah_num = verse.get("number", 1)
            words = verse.get("words", [])
            for word_idx, word_text in enumerate(words):
                location = f"{surah}:{ayah_num}:{word_idx + 1}"
                simplified_data[location] = {"text": word_text}
        
        # Save to Redis -q and initialize -r
        if redis_client.is_available() and simplified_data:
            try:
                redis_client.client.set(
                    key, 
                    json.dumps(simplified_data, ensure_ascii=False), 
                    ex=SESSION_TTL
                )
                init_recitation_status(session_id, simplified_data)
            except:
                pass
        
        return simplified_data
    
    return {}


def save_session_metadata(session_id: str, data: dict) -> bool:
    """
    Save session metadata to Redis Hash (SIMPLIFIED)
    Key: {session_id}-s
    
    Only essential fields:
    - surah, location, mode, user_uuid, user_name, status, created_at, updated_at
    
    REMOVED: stats, user_id, word, word_status_map, juz_number, user_email, ayah, page_number
    (word_status_map moved to {session_id}-r)
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}{KEY_SESSION_META}"
    
    # Only keep essential fields
    essential_fields = ["surah", "location", "mode", "user_uuid", "user_name", "status", "created_at"]
    mapping = {"updated_at": str(time.time())}
    
    for field in essential_fields:
        if field in data:
            v = data[field]
            mapping[field] = str(v) if v is not None else ""
    
    redis_client.client.hset(key, mapping=mapping)
    redis_client.client.expire(key, SESSION_TTL)
    print(f"[REDIS] Session metadata saved: {key}")
    return True


def get_session_metadata(session_id: str) -> dict:
    """
    Get session metadata from Redis Hash (SIMPLIFIED)
    """
    if not redis_client.is_available():
        return {}
    
    key = f"{session_id}{KEY_SESSION_META}"
    data = redis_client.client.hgetall(key)
    if not data:
        return {}
    
    result = {}
    for k, v in data.items():
        if v == "":
            result[k] = None
        else:
            # Try to parse numbers
            try:
                if "." in v:
                    result[k] = float(v)
                else:
                    result[k] = int(v)
            except:
                result[k] = v
    
    return result


def update_word_status(session_id: str, surah: int, ayah: int, word_index: int, status: str) -> bool:
    """
    Update single word status in Redis -r hash
    NEW FORMAT: Uses {session_id}-r with location keys
    
    Status codes: 0=unread, 1=mismatched, 2=close, 3=matched
    """
    if not redis_client.is_available():
        return False
    
    # Build location key
    location = f"{surah}:{ayah}:{word_index + 1}"  # word_index is 0-based, location is 1-based
    
    # Convert status string to code
    status_code = status_string_to_code(status)
    
    # Update in -r hash
    return update_recitation_status(session_id, location, status_code)


def update_session_stats(session_id: str, stats: dict) -> bool:
    """
    Update session statistics in Redis Hash
    stats: {total_words_read, matched, mismatched, skipped, accuracy, ayahs_completed, ...}
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}{KEY_SESSION_META}"
    redis_client.client.hset(key, "stats", json.dumps(stats, ensure_ascii=False))
    redis_client.client.hset(key, "updated_at", str(time.time()))
    return True


def update_session_location(
    session_id: str, 
    surah: int, 
    ayah: int, 
    word: int, 
    position: int = None
) -> bool:
    """
    Update current location in Redis Hash
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}{KEY_SESSION_META}"
    location = f"{surah}:{ayah}:{word}"
    mapping = {
        "surah": str(surah),
        "ayah": str(ayah),
        "word": str(word),
        "location": location,
        "updated_at": str(time.time())
    }
    if position is not None:
        mapping["position"] = str(position)
    redis_client.client.hset(key, mapping=mapping)
    return True
