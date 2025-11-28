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
    
    # ✅ Session-specific word storage: {session_id}-results:{surah}
    def save_word_result(self, session_id: str, surah: int, ayah: int, word: int, status: str, similarity: float = 0.0, ttl: int = 86400):
        """
        Save word result to Redis using session-specific surah-based JSON storage.
        Format: {session_id}-results:{surah} → {"1:1:0": {"status": "benar", "similarity": 0.6667, "timestamp": 123}}
        """
        if not self.client:
            return False
        
        try:
            key = f"{session_id}-results:{surah}"
            location = f"{surah}:{ayah}:{word}"
            
            # Get current surah data or create new
            current_data = self.client.get(key)
            surah_data = json.loads(current_data) if current_data else {}
            
            # Update word result
            surah_data[location] = {
                "status": status,
                "similarity": similarity,
                "timestamp": int(time.time())
            }
            
            # Save back to Redis
            self.client.set(key, json.dumps(surah_data), ex=ttl)
            return True
        except Exception as e:
            print(f"Redis save word error: {e}")
            return False
    
    def get_surah_results(self, session_id: str, surah: int) -> Dict[str, Any]:
        """
        Get all word results for a surah in a specific session.
        Returns: {"1:1:0": {"status": "benar", ...}, "1:1:1": {...}, ...}
        """
        if not self.client:
            return {}
        
        try:
            key = f"{session_id}-results:{surah}"
            data = self.client.get(key)
            return json.loads(data) if data else {}
        except Exception as e:
            print(f"Redis get surah error: {e}")
            return {}
    
    def save_surah_results_batch(self, session_id: str, surah: int, word_status_map: Dict[int, Dict[int, str]], ttl: int = 86400):
        """
        Save multiple word results for a surah in one operation.
        word_status_map format: {ayah: {word: status}}
        Example: {1: {0: "benar", 1: "benar", 2: "salah"}, 2: {0: "benar"}}
        """
        if not self.client:
            return False
        
        try:
            key = f"{session_id}-results:{surah}"
            surah_data = {}
            
            for ayah, words in word_status_map.items():
                for word, status in words.items():
                    location = f"{surah}:{ayah}:{word}"
                    surah_data[location] = {
                        "status": status,
                        "timestamp": int(time.time())
                    }
            
            self.client.set(key, json.dumps(surah_data), ex=ttl)
            print(f"✅ Saved {len(surah_data)} words for session {session_id}, surah {surah} to Redis")
            return True
        except Exception as e:
            print(f"Redis batch save error: {e}")
            return False
    
    def delete_surah_results(self, session_id: str, surah: int):
        """Delete all word results for a surah in a specific session."""
        if not self.client:
            return
        try:
            self.client.delete(f"{session_id}-results:{surah}")
        except Exception as e:
            print(f"Redis delete surah error: {e}")

# Global instance
redis_client = RedisClient()
