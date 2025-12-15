# app/services/recitation_service.py
"""
Recitation Status Service
Manages word-by-word recitation status in Redis
"""

import json
from typing import Dict, Optional

from ..redis_client import redis_client
from .constants import (
    SESSION_TTL,
    KEY_RECITATION,
    STATUS_STRING_TO_CODE,
    STATUS_CODE_TO_STRING,
    STATUS_UNREAD,
)


def init_recitation_status(session_id: str, quran_data: dict) -> bool:
    """
    Initialize recitation status for all words in session.
    Key: {session_id}-r (Redis String with JSON)
    
    Status codes:
    - 0 = belum dibaca (unread/pending)
    - 1 = salah (mismatched/wrong)
    - 2 = hampir benar (close/almost)
    - 3 = benar (matched/correct)
    
    Example: {"114:1:1": 0, "114:1:2": 0, ...}
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}{KEY_RECITATION}"
    
    # Check if already exists
    if redis_client.client.exists(key):
        print(f"[RECITE] Status already exists: {key}")
        return True
    
    # Initialize all words with status 0 (unread)
    status_data = {location: STATUS_UNREAD for location in quran_data.keys()}
    
    redis_client.client.set(
        key, 
        json.dumps(status_data, ensure_ascii=False), 
        ex=SESSION_TTL
    )
    print(f"[RECITE] Initialized {len(status_data)} words with status 0 in {key}")
    
    return True


def update_recitation_status(session_id: str, location: str, status_code: int) -> bool:
    """
    Update recitation status for a single word.
    
    Status codes:
    - 0 = belum dibaca (unread)
    - 1 = salah (mismatched)
    - 2 = hampir benar (close)
    - 3 = benar (matched)
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}{KEY_RECITATION}"
    
    # Get current data
    existing = redis_client.client.get(key)
    if existing:
        status_data = json.loads(existing)
        status_data[location] = status_code
        redis_client.client.set(
            key, 
            json.dumps(status_data, ensure_ascii=False), 
            ex=SESSION_TTL
        )
        return True
    
    return False


def get_recitation_status(session_id: str) -> dict:
    """
    Get all recitation statuses for session.
    Returns: {"114:1:1": 3, "114:1:2": 0, ...}
    """
    if not redis_client.is_available():
        return {}
    
    key = f"{session_id}{KEY_RECITATION}"
    data = redis_client.client.get(key)
    
    if data:
        return json.loads(data)
    return {}


def status_string_to_code(status_str: str) -> int:
    """Convert status string to numeric code
    
    Status codes:
    - 0 = unread (belum dibaca) - abu-abu
    - 1 = mismatched (gagal) - merah
    - 2 = close (hampir benar/sukses) - hijau
    - 3 = matched (sukses) - hijau
    - 4 = processing (sedang diproses) - biru/kuning
    """
    return STATUS_STRING_TO_CODE.get(status_str.lower(), STATUS_UNREAD)


def status_code_to_string(code: int) -> str:
    """Convert numeric code to status string"""
    return STATUS_CODE_TO_STRING.get(code, "pending")


def recitation_to_word_status_map(session_id: str) -> dict:
    """
    Convert {session_id}-r format to word_status_map format for Supabase compatibility.
    
    Input (-r format): {"114:1:1": 3, "114:1:2": 0, ...}
    Output (old format): {"1": {"0": "matched", "1": "pending", ...}, "2": {...}}
    """
    recitation_data = get_recitation_status(session_id)
    print(f"[DEBUG recitation_to_wsm] Got {len(recitation_data)} entries from -r")
    if not recitation_data:
        return {}
    
    word_status_map = {}
    recited_count = 0
    for location, status_code in recitation_data.items():
        parts = location.split(":")
        if len(parts) == 3:
            ayah = parts[1]  # Keep as string for JSON compatibility
            word_idx = str(int(parts[2]) - 1)  # Convert 1-based to 0-based
            
            if ayah not in word_status_map:
                word_status_map[ayah] = {}
            
            # Only include words that have been recited (status > 0)
            status_int = int(status_code) if isinstance(status_code, str) else status_code
            if status_int > 0:
                word_status_map[ayah][word_idx] = status_code_to_string(status_int)
                recited_count += 1
    
    print(f"[DEBUG recitation_to_wsm] Converted {recited_count} recited words to wsm")
    return word_status_map


def word_status_map_to_recitation(session_id: str, surah: int, word_status_map: dict) -> bool:
    """
    Convert word_status_map (from Supabase) back to {session_id}-r format.
    Used when restoring session from Supabase.
    
    Input (old format): {"1": {"0": "matched", "1": "close", ...}, "2": {...}}
    Output (-r format): {"114:1:1": 3, "114:1:2": 2, ...}
    """
    if not redis_client.is_available() or not word_status_map:
        return False
    
    key = f"{session_id}{KEY_RECITATION}"
    
    # Build recitation data from word_status_map
    recitation_data = {}
    for ayah_str, words in word_status_map.items():
        for word_idx_str, status_str in words.items():
            # Convert to location format (1-based word index)
            location = f"{surah}:{ayah_str}:{int(word_idx_str) + 1}"
            recitation_data[location] = status_string_to_code(status_str)
    
    if recitation_data:
        redis_client.client.set(
            key, 
            json.dumps(recitation_data, ensure_ascii=False), 
            ex=SESSION_TTL
        )
        print(f"[RESTORE] Restored {len(recitation_data)} word statuses to {key}")
        return True
    
    return False


def calculate_stats_from_recitation(session_id: str) -> dict:
    """
    Calculate statistics from {session_id}-r data.
    
    Returns: {"total": 20, "matched": 15, "mismatched": 3, "close": 2, "accuracy": 75.0}
    """
    recitation_data = get_recitation_status(session_id)
    if not recitation_data:
        return {"total": 0, "matched": 0, "mismatched": 0, "close": 0, "accuracy": 0.0}
    
    total = 0
    matched = 0
    mismatched = 0
    close = 0
    
    for status_code in recitation_data.values():
        if status_code > 0:  # Only count recited words
            total += 1
            if status_code == 3:
                matched += 1
            elif status_code == 2:
                close += 1
            elif status_code == 1:
                mismatched += 1
    
    accuracy = (matched / total * 100) if total > 0 else 0.0
    
    return {
        "total": total,
        "matched": matched,
        "mismatched": mismatched,
        "close": close,
        "accuracy": round(accuracy, 1)
    }
