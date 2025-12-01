"""
Quran Words Preloader - FIXED VERSION with pagination and better error handling

Redis Structure:
- quran-q:{surah} = {"1:1:1": {"text": "...", "surah": 1, "ayah": 1, "word": 1}, ...}
- quran-meta:total_words = "77430"
- quran-meta:loaded_at = "2025-01-01T00:00:00"
- quran-meta:version = "2.0-fixed"
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
import asyncio
import json
import time
import os
import httpx
from dotenv import load_dotenv

load_dotenv()


class QuranPreloaderFixed:
    def __init__(self, redis_client, supabase_client=None):
        self.redis = redis_client
        
        # Use direct httpx for Supabase API (not supabase-py)
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        self.headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json"
        }
        
        # Expected ayah counts per surah
        self.AYAH_COUNTS = [
            7, 286, 200, 176, 120, 165, 206, 75, 129, 109,  # 1-10
            123, 111, 43, 52, 99, 128, 111, 110, 98, 135,   # 11-20
            112, 78, 118, 64, 77, 227, 93, 88, 69, 60,      # 21-30
            34, 30, 73, 54, 45, 83, 182, 88, 75, 85,        # 31-40
            54, 53, 89, 59, 37, 35, 38, 29, 18, 45,         # 41-50
            60, 49, 62, 55, 78, 96, 29, 22, 24, 13,         # 51-60
            14, 11, 11, 18, 12, 12, 30, 52, 52, 44,         # 61-70
            28, 28, 20, 56, 40, 31, 50, 40, 46, 42,         # 71-80
            29, 19, 36, 25, 22, 17, 19, 26, 30, 20,         # 81-90
            15, 21, 11, 8, 8, 19, 5, 8, 8, 11,              # 91-100
            11, 8, 3, 9, 5, 4, 7, 3, 6, 3,                  # 101-110
            5, 4, 5, 6                                       # 111-114
        ]
    
    def _is_ayah_number(self, text: str) -> bool:
        """
        Check if text is an ayah number marker
        
        Ayah numbers are ONLY Arabic digit ornaments like: ١ ٢ ٣
        Valid words even if short should NOT be filtered
        
        Returns:
            True if text is ayah number marker, False otherwise
        """
        if not text:
            return False
        
        # Strip spaces
        text = text.strip()
        
        # Must be very short (1-3 chars)
        if len(text) > 3:
            return False
        
        # Must contain ONLY Arabic digits and optional decorations
        arabic_digits = '٠١٢٣٤٥٦٧٨٩'
        
        # Check if all chars are either digits or spaces
        if not all(c in arabic_digits + ' ' for c in text):
            return False
        
        # Must have at least one digit
        if not any(c in arabic_digits for c in text):
            return False
        
        # If we reach here, it's likely an ayah number
        return True
    
    async def load_surah_from_supabase(
        self,
        surah_num: int,
        force_reload: bool = False
    ) -> Dict[str, Any]:
        """
        Load single surah from Supabase with pagination using httpx
        
        Args:
            surah_num: Surah number (1-114)
            force_reload: Reload even if in cache
        
        Returns:
            Dict with surah data: {"1:1:1": {"text": "..."}, ...}
        """
        print(f"Loading Surah {surah_num} from Supabase...")
        
        # Check cache first
        if not force_reload:
            key = f"quran-q:{surah_num}"
            if self.redis.is_available() and self.redis.client.exists(key):
                print(f"  [CACHE HIT] Already in Redis")
                data = self.redis.client.get(key)
                return json.loads(data) if data else {}
        
        if not self.supabase_url or not self.service_key:
            print(f"  [ERROR] Supabase not configured")
            return {}
        
        surah_dict = {}
        offset = 0
        limit = 1000
        total_fetched = 0
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                # Fetch batch with pagination using REST API
                try:
                    url = (
                        f"{self.supabase_url}/rest/v1/words?"
                        f"surah=eq.{surah_num}"
                        f"&select=surah,ayah,word,text"
                        f"&order=ayah.asc,word.asc"
                        f"&offset={offset}&limit={limit}"
                    )
                    
                    response = await client.get(url, headers=self.headers)
                    
                    if response.status_code != 200:
                        print(f"  [ERROR] HTTP {response.status_code}: {response.text[:100]}")
                        break
                    
                    data = response.json()
                    
                    if not data or len(data) == 0:
                        break
                    
                    batch_size = len(data)
                    total_fetched += batch_size
                    
                    # Process batch
                    for word_data in data:
                        ayah = word_data.get('ayah')
                        word_num = word_data.get('word')
                        text = word_data.get('text')
                        
                        # Validate fields
                        if not text:
                            continue
                        
                        if ayah is None or word_num is None:
                            continue
                        
                        # Skip ayah number markers
                        if self._is_ayah_number(text):
                            continue
                        
                        location = f"{surah_num}:{ayah}:{word_num}"
                        surah_dict[location] = {
                            "text": text,
                            "surah": surah_num,
                            "ayah": ayah,
                            "word": word_num
                        }
                    
                    # Check if more data available
                    if batch_size < limit:
                        break  # Last batch
                    
                    offset += limit
                    
                except Exception as e:
                    print(f"  [ERROR] Failed at offset {offset}: {e}")
                    break
        
        print(f"  [OK] Fetched {total_fetched} rows, saved {len(surah_dict)} words")
        
        # Verify completeness
        expected_ayahs = self.AYAH_COUNTS[surah_num - 1]
        ayahs_found = set()
        for location in surah_dict.keys():
            parts = location.split(':')
            if len(parts) >= 2:
                ayahs_found.add(int(parts[1]))
        
        if len(ayahs_found) < expected_ayahs:
            print(f"  [WARNING] Incomplete: {len(ayahs_found)}/{expected_ayahs} ayahs")
        
        return surah_dict
    
    async def load_quran_to_redis(self, force_reload: bool = False) -> bool:
        """
        Load all Quran data to Redis with proper pagination
        
        Args:
            force_reload: Force reload even if already cached
        
        Returns:
            True if successful
        """
        if not self.redis.is_available():
            print("[ERROR] Redis not available")
            return False
        
        # Check if already loaded
        if not force_reload and self.redis.client.exists("quran-meta:loaded_at"):
            total_words = self.redis.client.get("quran-meta:total_words")
            loaded_at = self.redis.client.get("quran-meta:loaded_at")
            print("=" * 60)
            print("[OK] Quran cache already loaded")
            print(f"    Total words: {total_words}")
            print(f"    Loaded at: {loaded_at}")
            print("=" * 60)
            return True
        
        print("=" * 60)
        print("LOADING QURAN TO REDIS (WITH PAGINATION)")
        print("=" * 60)
        
        total_words = 0
        success_count = 0
        failed_surahs = []
        
        start_time = time.time()
        
        # Load each surah
        for surah_num in range(1, 115):
            try:
                surah_data = await self.load_surah_from_supabase(surah_num, force_reload)
                
                if not surah_data:
                    failed_surahs.append(surah_num)
                    print(f"  [FAILED] Surah {surah_num}: No data")
                    continue
                
                # Save to Redis
                key = f"quran-q:{surah_num}"
                value = json.dumps(surah_data, ensure_ascii=False)
                self.redis.client.set(key, value)
                
                total_words += len(surah_data)
                success_count += 1
                
                # Progress indicator
                if surah_num % 10 == 0:
                    print(f"Progress: {surah_num}/114 surahs ({total_words} words)")
            
            except Exception as e:
                failed_surahs.append(surah_num)
                print(f"  [ERROR] Surah {surah_num}: {e}")
        
        elapsed = time.time() - start_time
        
        # Save metadata
        self.redis.client.set("quran-meta:total_words", total_words)
        self.redis.client.set("quran-meta:loaded_at", datetime.now().isoformat())
        self.redis.client.set("quran-meta:version", "2.0-fixed")
        self.redis.client.set("quran-meta:load_time_seconds", int(elapsed))
        
        print("=" * 60)
        print("LOADING COMPLETE")
        print("=" * 60)
        print(f"Success: {success_count}/114 surahs")
        print(f"Total words: {total_words}")
        print(f"Time: {elapsed:.1f}s")
        
        if failed_surahs:
            print(f"[WARNING] Failed surahs: {failed_surahs}")
            return False
        
        print("[SUCCESS] All surahs loaded!")
        return True
    
    async def ensure_surah_loaded(self, surah_num: int) -> bool:
        """
        Lazy load: Ensure surah is in Redis (load if missing)
        
        Args:
            surah_num: Surah number (1-114)
        
        Returns:
            True if loaded
        """
        if not self.redis.is_available():
            return False
        
        key = f"quran-q:{surah_num}"
        
        # Check cache
        if self.redis.client.exists(key):
            return True
        
        # Load from Supabase
        print(f"[LAZY LOAD] Loading Surah {surah_num}...")
        surah_data = await self.load_surah_from_supabase(surah_num)
        
        if not surah_data:
            return False
        
        # Save to Redis
        value = json.dumps(surah_data, ensure_ascii=False)
        self.redis.client.set(key, value)
        
        return True
    
    async def get_word(self, surah: int, ayah: int, word_index: int) -> Optional[str]:
        """
        Get word with lazy loading
        
        Returns:
            Arabic text or None
        """
        if not self.redis.is_available():
            return None
        
        # Ensure surah loaded
        await self.ensure_surah_loaded(surah)
        
        try:
            key = f"quran-q:{surah}"
            value = self.redis.client.get(key)
            
            if not value:
                return None
            
            surah_data = json.loads(value)
            location = f"{surah}:{ayah}:{word_index}"
            word_data = surah_data.get(location)
            
            return word_data.get("text") if word_data else None
        except Exception as e:
            print(f"[ERROR] Getting word {surah}:{ayah}:{word_index}: {e}")
            return None
    
    async def get_ayah_words(self, surah: int, ayah: int, word_count: int) -> List[str]:
        """
        Get all words for an ayah
        
        Returns:
            List of Arabic words
        """
        if not self.redis.is_available():
            return [''] * word_count
        
        # Ensure surah loaded
        await self.ensure_surah_loaded(surah)
        
        try:
            key = f"quran-q:{surah}"
            value = self.redis.client.get(key)
            
            if not value:
                return [''] * word_count
            
            surah_data = json.loads(value)
            words = []
            
            for i in range(1, word_count + 1):
                location = f"{surah}:{ayah}:{i}"
                word_data = surah_data.get(location)
                words.append(word_data.get("text", "") if word_data else "")
            
            return words
        except Exception as e:
            print(f"[ERROR] Getting ayah words {surah}:{ayah}: {e}")
            return [''] * word_count
    
    def clear_cache(self) -> bool:
        """Clear all Quran data from Redis"""
        if not self.redis.is_available():
            return False
        
        print("Clearing Quran cache...")
        
        # Delete all quran-q:* keys
        pattern = "quran-q:*"
        keys = self.redis.client.keys(pattern)
        
        if keys:
            self.redis.client.delete(*keys)
            print(f"  Deleted {len(keys)} surah keys")
        
        # Delete metadata
        self.redis.client.delete("quran-meta:total_words")
        self.redis.client.delete("quran-meta:loaded_at")
        self.redis.client.delete("quran-meta:version")
        self.redis.client.delete("quran-meta:load_time_seconds")
        
        print("[OK] Cache cleared")
        return True
    
    def get_stats(self) -> dict:
        """Get cache statistics"""
        if not self.redis.is_available():
            return {"available": False}
        
        total_words = self.redis.client.get("quran-meta:total_words")
        loaded_at = self.redis.client.get("quran-meta:loaded_at")
        version = self.redis.client.get("quran-meta:version")
        load_time = self.redis.client.get("quran-meta:load_time_seconds")
        
        return {
            "available": True,
            "total_words": int(total_words) if total_words else 0,
            "loaded_at": loaded_at,
            "version": version,
            "load_time_seconds": int(load_time) if load_time else None,
        }
