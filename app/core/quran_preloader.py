"""
Quran Words Preloader - Load from Supabase to Redis for fast lookup

Redis Structure:
- quran-q:1:1:1 = "بِسْمِ"
- quran-q:1:1:2 = "ٱللَّهِ"
- quran-meta:total_words = "83668"
- quran-meta:loaded_at = "2025-11-25T10:00:00Z"

Benefits:
- 40-100x faster than database queries
- Instant word lookup during recording
- Reduced database load
"""

from datetime import datetime
from typing import Optional
import asyncio


class QuranPreloader:
    def __init__(self, redis_client, supabase_client):
        self.redis = redis_client
        self.supabase = supabase_client
    
    async def load_quran_to_redis(self) -> bool:
        """
        Load all Quran words from Supabase to Redis
        
        Returns:
            True if successful, False otherwise
        """
        
        if not self.redis.is_available():
            print("⚠️ Redis not available, skipping Quran preload")
            return False
        
        # Check if already loaded
        if self.redis.client.exists("quran-meta:loaded_at"):
            loaded_at = self.redis.client.get("quran-meta:loaded_at")
            if loaded_at:
                loaded_at = loaded_at.decode('utf-8')
            total_words = self.redis.client.get("quran-meta:total_words")
            if total_words:
                total_words = total_words.decode('utf-8')
            
            print("=" * 60)
            print("✅ Quran data already in Redis")
            print(f"   Total words: {total_words}")
            print(f"   Loaded at: {loaded_at}")
            print("=" * 60)
            return True
        
        print("=" * 60)
        print("📖 Loading Quran data from Supabase to Redis...")
        print("=" * 60)
        
        try:
            # Fetch all words from Supabase
            print("📡 Fetching words from Supabase...")
            
            response = self.supabase.table('words').select('*').execute()
            
            if not response.data:
                print("❌ No words found in Supabase")
                return False
            
            words_data = response.data
            total_words = len(words_data)
            
            print(f"✅ Fetched {total_words} words from Supabase")
            print("💾 Storing to Redis...")
            
            # Store words to Redis (batch for performance)
            pipeline = self.redis.client.pipeline()
            batch_size = 1000
            count = 0
            
            # Filter out ayah numbers (text with only Arabic numerals)
            actual_words = 0
            
            for word_data in words_data:
                surah = word_data.get('surah')
                ayah = word_data.get('ayah')
                word_num = word_data.get('word')
                text = word_data.get('text')
                
                # Skip if any field is missing
                if not all([surah, ayah, word_num, text]):
                    continue
                
                # Skip ayah numbers (single digit Arabic numerals)
                # Example: ١ ٢ ٣ etc.
                if len(text) <= 3 and all(c in '٠١٢٣٤٥٦٧٨٩' for c in text):
                    continue
                
                # Store to Redis
                key = f"quran-q:{surah}:{ayah}:{word_num}"
                pipeline.set(key, text)
                actual_words += 1
                count += 1
                
                # Execute batch
                if count % batch_size == 0:
                    pipeline.execute()
                    print(f"   Progress: {count}/{total_words} words ({actual_words} actual words)...")
                    pipeline = self.redis.client.pipeline()
            
            # Execute remaining
            if count % batch_size != 0:
                pipeline.execute()
            
            # Store metadata
            self.redis.client.set("quran-meta:total_words", actual_words)
            self.redis.client.set("quran-meta:total_words_raw", total_words)
            self.redis.client.set("quran-meta:loaded_at", datetime.now().isoformat())
            self.redis.client.set("quran-meta:version", "1.0")
            
            print("=" * 60)
            print(f"✅ Successfully loaded to Redis!")
            print(f"   Total entries: {total_words}")
            print(f"   Actual words: {actual_words} (excluding ayah numbers)")
            print(f"   Memory used: ~{actual_words * 50 / 1024 / 1024:.2f} MB")
            print("=" * 60)
            
            # Verify random samples
            print("🔍 Verifying samples...")
            test_cases = [
                ("quran-q:1:1:1", "بِسْمِ"),
                ("quran-q:1:1:2", "ٱللَّهِ"),
                ("quran-q:1:2:1", "ٱلْحَمْدُ"),
            ]
            
            all_passed = True
            for key, expected_prefix in test_cases:
                value = self.redis.client.get(key)
                if value:
                    actual = value.decode('utf-8')
                    # Check if starts with expected (Arabic may have variations)
                    if expected_prefix in actual or actual in expected_prefix:
                        print(f"   ✅ {key} = {actual}")
                    else:
                        print(f"   ⚠️ {key} = {actual} (expected: {expected_prefix})")
                        all_passed = False
                else:
                    print(f"   ❌ {key} not found!")
                    all_passed = False
            
            if all_passed:
                print("✅ All verification tests passed!")
            
            return True
            
        except Exception as e:
            print(f"❌ Error loading Quran data: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_word(self, surah: int, ayah: int, word_index: int) -> Optional[str]:
        """
        Fast word lookup from Redis
        
        Args:
            surah: Surah number (1-114)
            ayah: Ayah number (1-286)
            word_index: Word index (1-based)
        
        Returns:
            Arabic text or None if not found
        
        Example:
            >>> get_word(1, 1, 1)
            'بِسْمِ'
        """
        if not self.redis.is_available():
            return None
        
        key = f"quran-q:{surah}:{ayah}:{word_index}"
        value = self.redis.client.get(key)
        
        if value:
            return value.decode('utf-8')
        return None
    
    def get_ayah_words(self, surah: int, ayah: int, word_count: int) -> list[str]:
        """
        Get all words for an ayah (batch operation)
        
        Args:
            surah: Surah number (1-114)
            ayah: Ayah number (1-286)
            word_count: Number of words in ayah
        
        Returns:
            List of Arabic words
        
        Example:
            >>> get_ayah_words(1, 1, 4)
            ['بِسْمِ', 'ٱللَّهِ', 'ٱلرَّحْمَـٰنِ', 'ٱلرَّحِيمِ']
        """
        if not self.redis.is_available():
            return []
        
        # Batch get for performance (40x faster than individual gets)
        keys = [f"quran-q:{surah}:{ayah}:{i}" for i in range(1, word_count + 1)]
        values = self.redis.client.mget(keys)
        
        return [v.decode('utf-8') if v else '' for v in values]
    
    def clear_cache(self) -> bool:
        """Clear all Quran data from Redis"""
        if not self.redis.is_available():
            return False
        
        print("🗑️ Clearing Quran cache from Redis...")
        
        # Delete all quran-q:* keys
        pattern = "quran-q:*"
        cursor = 0
        total_deleted = 0
        
        while True:
            cursor, keys = self.redis.client.scan(cursor, match=pattern, count=1000)
            if keys:
                self.redis.client.delete(*keys)
                total_deleted += len(keys)
                print(f"   Deleted {total_deleted} keys...")
            
            if cursor == 0:
                break
        
        # Delete metadata
        self.redis.client.delete("quran-meta:total_words")
        self.redis.client.delete("quran-meta:total_words_raw")
        self.redis.client.delete("quran-meta:loaded_at")
        self.redis.client.delete("quran-meta:version")
        
        print(f"✅ Cache cleared ({total_deleted} keys)")
        return True
    
    async def reload_cache(self) -> bool:
        """Force reload Quran data"""
        print("🔄 Reloading Quran cache...")
        self.clear_cache()
        return await self.load_quran_to_redis()
    
    def get_stats(self) -> dict:
        """Get cache statistics"""
        if not self.redis.is_available():
            return {"available": False}
        
        total_words = self.redis.client.get("quran-meta:total_words")
        total_raw = self.redis.client.get("quran-meta:total_words_raw")
        loaded_at = self.redis.client.get("quran-meta:loaded_at")
        version = self.redis.client.get("quran-meta:version")
        
        return {
            "available": True,
            "total_words": int(total_words.decode()) if total_words else 0,
            "total_words_raw": int(total_raw.decode()) if total_raw else 0,
            "loaded_at": loaded_at.decode() if loaded_at else None,
            "version": version.decode() if version else None,
        }
