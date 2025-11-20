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
                print(f"✅ Redis Client initialized: {self.redis_url.split('@')[-1]}") # Log masked URL
            except Exception as e:
                print(f"❌ Failed to connect to Redis: {e}")
        else:
            print("⚠️ REDIS_URL not found in environment variables")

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
            print(f"❌ Redis save error: {e}")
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
            print(f"❌ Redis get error: {e}")
            return None

    def delete_session(self, session_id: str):
        if not self.client:
            return
        try:
            self.client.delete(f"session:{session_id}")
        except Exception as e:
            print(f"❌ Redis delete error: {e}")

# Global instance
redis_client = RedisClient()
