import os
import json
import time
from typing import Optional, Dict, Any
import redis
from dotenv import load_dotenv

load_dotenv()

class RedisClient:
    def __init__(self):
        self.redis_url = os.getenv("REDIS_URL")
        self.client = None
        if self.redis_url:
            try:
                self.client = redis.from_url(self.redis_url, decode_responses=True)
                print(f"Redis Client initialized: {self.redis_url.split('@')[-1]}") # Log masked URL
            except Exception as e:
                print(f"Failed to connect to Redis: {e}")
        else:
            print("REDIS_URL not found in environment variables")

    def is_available(self) -> bool:
        try:
            return self.client is not None and self.client.ping()
        except Exception:
            return False

    def save_session(self, session_id: str, data: Dict[str, Any], ttl: int = 3600 * 24):
        """
        Save session state to Redis.
        TTL defaults to 24 hours.
        """
        if not self.client:
            return False
        
        try:
            # Add timestamp
            data["updated_at"] = time.time()
            self.client.set(f"session:{session_id}", json.dumps(data), ex=ttl)
            return True
        except Exception as e:
            print(f"Redis save error: {e}")
            return False

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve session state from Redis.
        """
        if not self.client:
            return None
            
        try:
            data = self.client.get(f"session:{session_id}")
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            print(f"Redis get error: {e}")
            return None

    def delete_session(self, session_id: str):
        if not self.client:
            return
        try:
            self.client.delete(f"session:{session_id}")
        except Exception as e:
            print(f"Redis delete error: {e}")
    
    # =====================================================
    # Quran Cache Functions (quran-q:* keys)
    # =====================================================
    
    def get_quran_surah(self, surah: int) -> Dict[str, Any]:
        """
        Get Quran surah data from Redis cache.
        Key format: quran-q:{surah}
        Returns: {"1:1:1": {"text": "...", "surah": 1, "ayah": 1, "word": 1}, ...}
        """
        if not self.client:
            return {}
        
        try:
            key = f"quran-q:{surah}"
            data = self.client.get(key)
            return json.loads(data) if data else {}
        except Exception as e:
            print(f"Redis get quran error: {e}")
            return {}
    
    def get_quran_word(self, surah: int, ayah: int, word: int) -> Optional[str]:
        """
        Get single word from Quran cache.
        Returns: Arabic text or None
        """
        surah_data = self.get_quran_surah(surah)
        if not surah_data:
            return None
        
        location = f"{surah}:{ayah}:{word}"
        word_data = surah_data.get(location)
        return word_data.get("text") if word_data else None
    
    def is_quran_cached(self) -> bool:
        """Check if Quran data is loaded in Redis"""
        if not self.client:
            return False
        try:
            return self.client.exists("quran-meta:loaded_at") > 0
        except Exception:
            return False
    
    def get_quran_stats(self) -> Dict[str, Any]:
        """Get Quran cache statistics"""
        if not self.client:
            return {"available": False}
        
        try:
            total_words = self.client.get("quran-meta:total_words")
            loaded_at = self.client.get("quran-meta:loaded_at")
            version = self.client.get("quran-meta:version")
            
            return {
                "available": True,
                "total_words": int(total_words) if total_words else 0,
                "loaded_at": loaded_at,
                "version": version
            }
        except Exception as e:
            print(f"Redis stats error: {e}")
            return {"available": False}

# Global instance
redis_client = RedisClient()
