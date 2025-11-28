"""
Redis Session Manager - Clean structure for session and word results storage

Redis Structure:
1. Session Metadata: {session_id}-s (HASH)
   Example: 1763962863-s (session ID first, then -s)
   - id, user_id, setoran, ke, location, benar_count, salah_count, total_words, status, created, updated

2. Word Results: {session_id}-results:{surah} (STRING - JSON per surah)
   Example: 1763962863-results:1 (session ID first, then -results:surah)
   - Value: JSON object with all words for that surah
   - Example: {
       "1:1:1": {"status": "benar", "similarity": 0.78, "timestamp": 1234567890},
       "1:1:2": {"status": "salah", "similarity": 0.45, "timestamp": 1234567891}
     }
   - Each session has its own results (isolated per user/session)

TTL: 24 hours for both
"""

import json
import time
from typing import Dict, List, Optional
from .status_helper import get_word_status


class RedisSessionManager:
    """Manage recitation sessions in Redis with clean structure"""
    
    def __init__(self, redis_client):
        """
        Initialize with Redis client
        
        Args:
            redis_client: Redis client instance (should have is_available() method)
        """
        self.redis = redis_client
        self.ttl = 86400  # 24 hours in seconds
    
    def is_available(self) -> bool:
        """Check if Redis is available"""
        return self.redis and self.redis.is_available()
    
    def create_session(
        self,
        session_id: str,
        user_id: str,
        location: str,
        setoran: str = "surat",
        ke: str = "1"
    ) -> bool:
        """
        Create new session in Redis
        
        Args:
            session_id: Unique session ID
            user_id: User email or UUID
            location: Starting location (surah:ayah:word)
            setoran: Type of setoran (surat/juz/halaman)
            ke: Which surat/juz/page number
        
        Returns:
            True if created successfully
        """
        if not self.is_available():
            return False
        
        try:
            key = f"{session_id}-s"  # ✅ NEW FORMAT: session_id first
            now = time.time()
            
            data = {
                "id": session_id,
                "user_id": user_id,
                "setoran": setoran,
                "ke": ke,
                "location": location,
                "benar_count": "0",
                "salah_count": "0",
                "total_words": "0",
                "status": "active",
                "created": str(now),
                "updated": str(now)
            }
            
            # Save as HASH
            self.redis.client.hset(key, mapping=data)
            
            # Set TTL
            self.redis.client.expire(key, self.ttl)
            
            print(f"✅ Redis session created: {key}")
            return True
            
        except Exception as e:
            print(f"❌ Failed to create session: {e}")
            return False
    
    def save_word(
        self,
        session_id: str,
        surah: int,
        ayah: int,
        word: int,
        similarity: float,
        threshold: float = 0.55
    ) -> bool:
        """
        Save word result using session-specific surah-based JSON storage.
        
        ✅ FORMAT: {session_id}-results:{surah} → {"1:1:1": {"status": "benar", "similarity": 0.85, "timestamp": 123}}
        All words for a surah stored in ONE JSON object, per session (isolated).
        
        Args:
            session_id: Session ID (used in key for isolation)
            surah: Surah number
            ayah: Ayah number
            word: Word index (0-based)
            similarity: Similarity score (0.0-1.0)
            threshold: Threshold for "benar" (default 0.55)
        
        Returns:
            True if saved successfully
        """
        if not self.is_available():
            return False
        
        try:
            # Get status from similarity
            status = get_word_status(similarity, threshold)
            
            # ✅ FIXED: Use {session_id}-results:{surah} for session isolation
            key = f"{session_id}-results:{surah}"
            location = f"{surah}:{ayah}:{word}"
            
            # Get current surah data or create new
            current_data = self.redis.client.get(key)
            surah_data = json.loads(current_data) if current_data else {}
            
            # Update word result
            surah_data[location] = {
                "status": status,
                "similarity": round(similarity, 4),
                "timestamp": int(time.time())
            }
            
            # Save back to Redis
            self.redis.client.set(key, json.dumps(surah_data), ex=self.ttl)
            
            # Update session counters
            session_key = f"{session_id}-s"  # ✅ NEW FORMAT
            
            # Increment appropriate counter
            if status == "benar":
                self.redis.client.hincrby(session_key, "benar_count", 1)
            else:
                self.redis.client.hincrby(session_key, "salah_count", 1)
            
            # Increment total
            self.redis.client.hincrby(session_key, "total_words", 1)
            
            # Update location and timestamp
            location = f"{surah}:{ayah}:{word}"
            self.redis.client.hset(session_key, "location", location)
            self.redis.client.hset(session_key, "updated", str(time.time()))
            
            # Refresh TTL
            self.redis.client.expire(session_key, self.ttl)
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to save word: {e}")
            return False
    
    def get_session(self, session_id: str) -> Optional[Dict]:
        """
        Get session metadata
        
        Args:
            session_id: Session ID
        
        Returns:
            Dict with session data or None if not found
        """
        if not self.is_available():
            return None
        
        try:
            key = f"{session_id}-s"  # ✅ NEW FORMAT
            data = self.redis.client.hgetall(key)
            
            if not data:
                return None
            
            # Convert bytes to str if needed
            if isinstance(list(data.keys())[0], bytes):
                data = {k.decode(): v.decode() for k, v in data.items()}
            
            return data
            
        except Exception as e:
            print(f"❌ Failed to get session: {e}")
            return None
    
    def get_word_results(self, session_id: str, surah: Optional[int] = None) -> List[Dict]:
        """
        Get all word results from Redis for a specific session.
        
        ✅ FIXED: Uses {session_id}-results:{surah} format for session isolation.
        If surah is provided, only get that specific surah.
        
        Args:
            session_id: Session ID (used to get session-specific results)
            surah: Optional surah number to fetch specific surah data
        
        Returns:
            List of dicts with location, status, similarity, timestamp, etc.
        """
        if not self.is_available():
            return []
        
        try:
            results = []
            
            if surah is not None:
                # ✅ Efficient: Get specific surah data for this session
                key = f"{session_id}-results:{surah}"
                data = self.redis.client.get(key)
                if data:
                    if isinstance(data, bytes):
                        data = data.decode()
                    
                    surah_data = json.loads(data)
                    for location, word_data in surah_data.items():
                        # Parse location: "1:1:0" → surah=1, ayah=1, word=0
                        parts = location.split(":")
                        if len(parts) == 3:
                            results.append({
                                "location": location,
                                "surah": int(parts[0]),
                                "ayah": int(parts[1]),
                                "word": int(parts[2]),
                                "status": word_data.get("status", "pending"),
                                "similarity": word_data.get("similarity", 0.0),
                                "timestamp": word_data.get("timestamp", 0)
                            })
            else:
                # ✅ Get all results for this session (all surahs)
                pattern = f"{session_id}-results:*"
                keys = self.redis.client.keys(pattern)
                
                for key in keys:
                    if isinstance(key, bytes):
                        key = key.decode()
                    
                    data = self.redis.client.get(key)
                    if data:
                        if isinstance(data, bytes):
                            data = data.decode()
                        
                        surah_data = json.loads(data)
                        for location, word_data in surah_data.items():
                            parts = location.split(":")
                            if len(parts) == 3:
                                results.append({
                                    "location": location,
                                    "surah": int(parts[0]),
                                    "ayah": int(parts[1]),
                                    "word": int(parts[2]),
                                    "status": word_data.get("status", "pending"),
                                    "similarity": word_data.get("similarity", 0.0),
                                    "timestamp": word_data.get("timestamp", 0)
                                })
            
            # Sort by location
            results.sort(key=lambda x: (x["surah"], x["ayah"], x["word"]))
            
            return results
            
        except Exception as e:
            print(f"❌ Failed to get word results: {e}")
            return []
    
    def update_status(self, session_id: str, status: str) -> bool:
        """
        Update session status (active/paused/stopped)
        
        Args:
            session_id: Session ID
            status: New status
        
        Returns:
            True if updated successfully
        """
        if not self.is_available():
            return False
        
        try:
            key = f"{session_id}-s"  # ✅ NEW FORMAT
            self.redis.client.hset(key, "status", status)
            self.redis.client.hset(key, "updated", str(time.time()))
            self.redis.client.expire(key, self.ttl)
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to update status: {e}")
            return False
    
    def update_location(self, session_id: str, surah: int, ayah: int, word: int) -> bool:
        """
        Update current location
        
        Args:
            session_id: Session ID
            surah: Surah number
            ayah: Ayah number
            word: Word index
        
        Returns:
            True if updated successfully
        """
        if not self.is_available():
            return False
        
        try:
            key = f"{session_id}-s"  # ✅ NEW FORMAT
            location = f"{surah}:{ayah}:{word}"
            
            self.redis.client.hset(key, "location", location)
            self.redis.client.hset(key, "updated", str(time.time()))
            self.redis.client.expire(key, self.ttl)
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to update location: {e}")
            return False
    
    def delete_session(self, session_id: str) -> bool:
        """
        Delete session and all its word results
        
        Args:
            session_id: Session ID
        
        Returns:
            True if deleted successfully
        """
        if not self.is_available():
            return False
        
        try:
            # Delete session metadata
            session_key = f"{session_id}-s"
            self.redis.client.delete(session_key)
            
            # Delete all word results for this session
            pattern = f"{session_id}-results:*"
            keys = self.redis.client.keys(pattern)
            if keys:
                self.redis.client.delete(*keys)
            
            print(f"🗑️ Deleted session {session_id} and {len(keys) if keys else 0} word results")
            return True
            
        except Exception as e:
            print(f"❌ Failed to delete session: {e}")
            return False
    
    def get_accuracy(self, session_id: str) -> Dict:
        """
        Calculate accuracy from session counters
        
        Args:
            session_id: Session ID
        
        Returns:
            Dict with benar, salah, total, accuracy
        """
        session = self.get_session(session_id)
        
        if not session:
            return {"benar": 0, "salah": 0, "total": 0, "accuracy": 0.0}
        
        benar = int(session.get("benar_count", 0))
        salah = int(session.get("salah_count", 0))
        total = int(session.get("total_words", 0))
        
        accuracy = (benar / total * 100) if total > 0 else 0.0
        
        return {
            "benar": benar,
            "salah": salah,
            "total": total,
            "accuracy": round(accuracy, 2)
        }
