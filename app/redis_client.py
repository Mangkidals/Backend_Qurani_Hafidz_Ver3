import os
import json
import time
from typing import Optional, Dict, Any, List
import redis
from dotenv import load_dotenv
from dataclasses import dataclass
from enum import Enum

load_dotenv()


# =====================================================
# Plan & Rate Limit Definitions
# =====================================================

class UserPlan(Enum):
    FREE = "free"
    PREMIUM = "premium"


@dataclass
class PlanLimits:
    """Rate limits for each plan"""
    sessions_per_day: int
    session_duration_minutes: int
    api_calls_per_hour: int
    history_days: int
    features: List[str]


# Define limits for each plan (FREE & PREMIUM only)
PLAN_LIMITS: Dict[str, PlanLimits] = {
    "free": PlanLimits(
        sessions_per_day=3,
        session_duration_minutes=15,
        api_calls_per_hour=100,
        history_days=7,
        features=["basic_tracking", "word_detection", "basic_progress"]
    ),
    "premium": PlanLimits(
        sessions_per_day=999999,  # Unlimited
        session_duration_minutes=999999,  # Unlimited
        api_calls_per_hour=10000,
        history_days=999999,  # Unlimited
        features=[
            "basic_tracking", "word_detection", "basic_progress",
            "skip_detection", "insertion_detection", "repetition_detection",
            "tajweed_colors", "tajweed_detection", "tajweed_feedback",
            "mistake_history", "advanced_analytics", "audio_save",
            "session_resume", "unlimited_goals", "*"
        ]
    )
}


class RedisClient:
    def __init__(self):
        self.redis_url = os.getenv("REDIS_URL")
        self.client = None
        if self.redis_url:
            try:
                self.client = redis.from_url(self.redis_url, decode_responses=True)
                print(f"✅ Redis Client initialized: {self.redis_url.split('@')[-1]}")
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
    # Quran Cache Functions (q-* keys)
    # =====================================================
    
    def get_quran_surah(self, surah: int) -> Dict[str, Any]:
        """
        Get Quran surah data from Redis cache.
        Key format: q-{surah}
        Returns: {"1:1:1": {"text": "...", "surah": 1, "ayah": 1, "word": 1}, ...}
        """
        if not self.client:
            return {}
        
        try:
            key = f"q-{surah}"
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
    
    # =====================================================
    # User Cache & Plan Functions
    # =====================================================
    
    def cache_user_plan(self, user_id: str, plan: str, ttl: int = 300) -> bool:
        """
        Cache user's subscription plan.
        TTL defaults to 5 minutes.
        """
        if not self.client:
            return False
        
        try:
            key = f"user:{user_id}:plan"
            limits = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])
            
            data = {
                "plan": plan,
                "features": limits.features,
                "sessions_per_day": limits.sessions_per_day,
                "session_duration_minutes": limits.session_duration_minutes,
                "cached_at": time.time()
            }
            
            self.client.set(key, json.dumps(data), ex=ttl)
            return True
        except Exception as e:
            print(f"❌ Redis cache user plan error: {e}")
            return False
    
    def get_user_plan(self, user_id: str) -> Dict[str, Any]:
        """
        Get cached user plan info.
        Returns default free plan if not cached.
        """
        if not self.client:
            return {"plan": "free", "features": PLAN_LIMITS["free"].features}
        
        try:
            key = f"user:{user_id}:plan"
            data = self.client.get(key)
            
            if data:
                return json.loads(data)
            
            # Return default free plan
            return {
                "plan": "free",
                "features": PLAN_LIMITS["free"].features,
                "sessions_per_day": PLAN_LIMITS["free"].sessions_per_day,
                "session_duration_minutes": PLAN_LIMITS["free"].session_duration_minutes
            }
        except Exception as e:
            print(f"❌ Redis get user plan error: {e}")
            return {"plan": "free", "features": PLAN_LIMITS["free"].features}
    
    # =====================================================
    # Rate Limiting Functions
    # =====================================================
    
    def check_rate_limit(self, user_id: str, limit_type: str = "sessions") -> Dict[str, Any]:
        """
        Check if user is within rate limits.
        
        Args:
            user_id: User's ID
            limit_type: Type of limit ('sessions', 'api', 'duration')
            
        Returns:
            {
                'allowed': bool,
                'current': int,
                'limit': int,
                'remaining': int,
                'reset_in_seconds': int
            }
        """
        if not self.client:
            # If Redis unavailable, allow by default
            return {
                "allowed": True,
                "current": 0,
                "limit": 999999,
                "remaining": 999999,
                "reset_in_seconds": 0
            }
        
        try:
            # Get user's plan
            user_data = self.get_user_plan(user_id)
            plan = user_data.get("plan", "free")
            limits = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])
            
            # Get the appropriate limit
            if limit_type == "sessions":
                max_limit = limits.sessions_per_day
                ttl = 86400  # 24 hours
                key = f"ratelimit:{user_id}:sessions_daily"
            elif limit_type == "api":
                max_limit = limits.api_calls_per_hour
                ttl = 3600  # 1 hour
                key = f"ratelimit:{user_id}:api_hourly"
            elif limit_type == "duration":
                max_limit = limits.session_duration_minutes * 60  # Convert to seconds
                ttl = 86400  # 24 hours
                key = f"ratelimit:{user_id}:duration_daily"
            else:
                max_limit = 100
                ttl = 3600
                key = f"ratelimit:{user_id}:{limit_type}"
            
            # Get current count
            current = self.client.get(key)
            current = int(current) if current else 0
            
            # Get TTL
            remaining_ttl = self.client.ttl(key)
            if remaining_ttl < 0:
                remaining_ttl = ttl
            
            return {
                "allowed": current < max_limit,
                "current": current,
                "limit": max_limit,
                "remaining": max(0, max_limit - current),
                "reset_in_seconds": remaining_ttl,
                "plan": plan
            }
            
        except Exception as e:
            print(f"❌ Redis rate limit check error: {e}")
            return {
                "allowed": True,
                "current": 0,
                "limit": 999999,
                "remaining": 999999,
                "reset_in_seconds": 0
            }
    
    def increment_rate_limit(self, user_id: str, limit_type: str = "sessions", amount: int = 1) -> bool:
        """
        Increment rate limit counter.
        
        Args:
            user_id: User's ID
            limit_type: Type of limit ('sessions', 'api', 'duration')
            amount: Amount to increment (default 1)
            
        Returns:
            bool: True if successful
        """
        if not self.client:
            return False
        
        try:
            # Determine key and TTL
            if limit_type == "sessions":
                ttl = 86400  # 24 hours
                key = f"ratelimit:{user_id}:sessions_daily"
            elif limit_type == "api":
                ttl = 3600  # 1 hour
                key = f"ratelimit:{user_id}:api_hourly"
            elif limit_type == "duration":
                ttl = 86400  # 24 hours
                key = f"ratelimit:{user_id}:duration_daily"
            else:
                ttl = 3600
                key = f"ratelimit:{user_id}:{limit_type}"
            
            # Atomic increment with TTL
            # First check if key exists to determine if we need to set TTL
            exists = self.client.exists(key)
            
            # Increment the counter
            self.client.incrby(key, amount)
            
            # Set expiry only if this is a new key
            if not exists:
                self.client.expire(key, ttl)
            
            return True
            
        except Exception as e:
            print(f"❌ Redis increment rate limit error: {e}")
            return False
    
    def get_rate_limit_status(self, user_id: str) -> Dict[str, Any]:
        """
        Get complete rate limit status for a user.
        
        Returns all limit types and their current status.
        """
        return {
            "sessions": self.check_rate_limit(user_id, "sessions"),
            "api": self.check_rate_limit(user_id, "api"),
            "duration": self.check_rate_limit(user_id, "duration")
        }
    
    def reset_rate_limit(self, user_id: str, limit_type: str = None) -> bool:
        """
        Reset rate limit for a user (admin function).
        
        Args:
            user_id: User's ID
            limit_type: Specific limit to reset, or None for all
        """
        if not self.client:
            return False
        
        try:
            if limit_type:
                if limit_type == "sessions":
                    key = f"ratelimit:{user_id}:sessions_daily"
                elif limit_type == "api":
                    key = f"ratelimit:{user_id}:api_hourly"
                elif limit_type == "duration":
                    key = f"ratelimit:{user_id}:duration_daily"
                else:
                    key = f"ratelimit:{user_id}:{limit_type}"
                
                self.client.delete(key)
            else:
                # Reset all limits
                keys = [
                    f"ratelimit:{user_id}:sessions_daily",
                    f"ratelimit:{user_id}:api_hourly",
                    f"ratelimit:{user_id}:duration_daily"
                ]
                for key in keys:
                    self.client.delete(key)
            
            return True
            
        except Exception as e:
            print(f"❌ Redis reset rate limit error: {e}")
            return False
    
    def can_access_feature(self, user_id: str, feature: str) -> bool:
        """
        Check if user can access a specific feature based on their plan.
        
        Args:
            user_id: User's ID
            feature: Feature name to check
            
        Returns:
            bool: True if user can access the feature
        """
        user_data = self.get_user_plan(user_id)
        features = user_data.get("features", [])
        
        # Enterprise has all features
        if "*" in features:
            return True
        
        return feature in features


# Global instance
redis_client = RedisClient()
