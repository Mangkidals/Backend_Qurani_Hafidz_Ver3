# """
# Quran Words Preloader - Load from Supabase to Redis for fast lookup

# ✅ NEW Redis Structure (Surah-based JSON):
# - quran-q:1 = {"1:1:1": {"text": "بِسْمِ"}, "1:1:2": {"text": "ٱللَّهِ"}, ...}
# - quran-q:2 = {"2:1:1": {...}, "2:1:2": {...}, ...}
# - quran-meta:total_words = "83668"
# - quran-meta:loaded_at = "2025-11-25T10:00:00Z"

# Benefits:
# - 98% fewer keys (114 vs 77,000+)
# - Single GET per surah (vs thousands of MGET)
# - Faster preload (batch write entire surah)
# - Easier debugging (readable JSON)
# """

# from datetime import datetime
# from typing import Optional, Dict, Any
# import asyncio
# import json


# class QuranPreloader:
#     def __init__(self, redis_client, supabase_client):
#         self.redis = redis_client
#         self.supabase = supabase_client
    
#     async def ensure_surah_loaded(self, surah_num: int) -> bool:
#         """
#         ✅ LAZY LOADING: Load single surah on-demand
        
#         Check if surah is in Redis:
#         - If YES → Return immediately (cache hit!)
#         - If NO → Load from Supabase → Save to Redis → Return
        
#         This is called when user starts reciting a surah.
#         Next user reciting same surah gets instant cache hit!
        
#         Args:
#             surah_num: Surah number (1-114)
            
#         Returns:
#             True if surah is loaded (either from cache or fresh load)
#         """
#         if not self.redis.is_available():
#             print(f"⚠️ Redis not available, cannot load Surah {surah_num}")
#             return False
        
#         # Check if already in Redis (CACHE HIT!)
#         key = f"quran-q:{surah_num}"
#         if self.redis.client.exists(key):
#             print(f"✅ Surah {surah_num} already in cache (instant!)")
#             return True
        
#         # Not in cache, load from Supabase
#         print(f"📡 Loading Surah {surah_num} from Supabase (first time)...")
        
#         try:
#             # Fetch only this surah's words from Supabase
#             response = self.supabase.table('words').select('*').eq('surah', surah_num).execute()
            
#             if not response.data:
#                 print(f"❌ No words found for Surah {surah_num}")
#                 return False
            
#             words_data = response.data
#             print(f"📥 Fetched {len(words_data)} words for Surah {surah_num}")
            
#             # Organize words
#             surah_dict = {}
#             actual_words = 0
            
#             for word_data in words_data:
#                 ayah = word_data.get('ayah')
#                 word_num = word_data.get('word')
#                 text = word_data.get('text')
                
#                 if not all([ayah, word_num, text]):
#                     continue
                
#                 # Skip ayah number markers (pure digits)
#                 if text and len(text) <= 3 and all(c in '٠١٢٣٤٥٦٧٨٩ ' for c in text.strip()):
#                     if any(c in '٠١٢٣٤٥٦٧٨٩' for c in text):
#                         continue
                
#                 location = f"{surah_num}:{ayah}:{word_num}"
#                 surah_dict[location] = {
#                     "text": text,
#                     "surah": surah_num,
#                     "ayah": ayah,
#                     "word": word_num
#                 }
#                 actual_words += 1
            
#             # Save to Redis
#             value = json.dumps(surah_dict, ensure_ascii=False)
#             self.redis.client.set(key, value)
            
#             print(f"✅ Surah {surah_num} loaded to cache ({actual_words} words)")
#             return True
            
#         except Exception as e:
#             print(f"❌ Error loading Surah {surah_num}: {e}")
#             import traceback
#             traceback.print_exc()
#             return False
    
#     async def load_quran_to_redis(self) -> bool:
#         """
#         Load all Quran words from Supabase to Redis
        
#         Returns:
#             True if successful, False otherwise
#         """
        
#         if not self.redis.is_available():
#             print("⚠️ Redis not available, skipping Quran preload")
#             return False
        
#         # Check if already loaded
#         if self.redis.client.exists("quran-meta:loaded_at"):
#             loaded_at = self.redis.client.get("quran-meta:loaded_at")
#             # Redis client has decode_responses=True, so no need to decode
#             total_words = self.redis.client.get("quran-meta:total_words")
            
#             print("=" * 60)
#             print("✅ Quran data already in Redis")
#             print(f"   Total words: {total_words}")
#             print(f"   Loaded at: {loaded_at}")
#             print("=" * 60)
#             return True
        
#         print("=" * 60)
#         print("📖 Loading Quran data from Supabase to Redis...")
#         print("=" * 60)
        
#         try:
#             # Fetch all words from Supabase
#             print("📡 Fetching words from Supabase...")
            
#             response = self.supabase.table('words').select('*').execute()
            
#             if not response.data:
#                 print("❌ No words found in Supabase")
#                 return False
            
#             words_data = response.data
#             total_words = len(words_data)
            
#             print(f"✅ Fetched {total_words} words from Supabase")
#             print("💾 Organizing by surah...")
            
#             # ✅ NEW: Organize words by surah
#             surah_data = {}  # {surah: {"1:1:1": {"text": "..."}, ...}}
#             actual_words = 0
            
#             for word_data in words_data:
#                 surah = word_data.get('surah')
#                 ayah = word_data.get('ayah')
#                 word_num = word_data.get('word')
#                 text = word_data.get('text')
                
#                 # Skip if any field is missing
#                 if not all([surah, ayah, word_num, text]):
#                     continue
                
#                 # ✅ FIXED: Only skip pure ayah numbers (not valid words)
#                 # Ayah numbers are ONLY Arabic numerals, no letters
#                 # Example: ١ ٢ ٣ etc (pure numbers)
#                 # Valid words like لِلَّهِ should NOT be skipped!
#                 if text and len(text) <= 3 and all(c in '٠١٢٣٤٥٦٧٨٩ ' for c in text.strip()):
#                     # Double check it's really a number by checking if it contains ONLY digits
#                     if any(c in '٠١٢٣٤٥٦٧٨٩' for c in text):
#                         # This is likely an ayah number marker, skip it
#                         continue
                
#                 # Initialize surah dict if needed
#                 if surah not in surah_data:
#                     surah_data[surah] = {}
                
#                 # Store word data
#                 location = f"{surah}:{ayah}:{word_num}"
#                 surah_data[surah][location] = {
#                     "text": text,
#                     "surah": surah,
#                     "ayah": ayah,
#                     "word": word_num
#                 }
#                 actual_words += 1
            
#             print(f"✅ Organized into {len(surah_data)} surahs")
#             print(f"   Total actual words: {actual_words}")
            
#             # ✅ DEBUG: Print sample surah sizes
#             print("📊 Sample surah word counts:")
#             for surah_num in [1, 2, 36, 114]:
#                 if surah_num in surah_data:
#                     print(f"   Surah {surah_num}: {len(surah_data[surah_num])} words")
            
#             print("💾 Storing to Redis...")
            
#             # ✅ NEW: Store each surah as one JSON
#             pipeline = self.redis.client.pipeline()
            
#             for surah_num, words in surah_data.items():
#                 key = f"quran-q:{surah_num}"
#                 value = json.dumps(words, ensure_ascii=False)
#                 pipeline.set(key, value)
                
#                 if surah_num % 10 == 0:
#                     print(f"   Progress: Surah {surah_num}/114 ({len(words)} words)...")
            
#             # Execute all at once
#             pipeline.execute()
            
#             # Store metadata
#             self.redis.client.set("quran-meta:total_words", actual_words)
#             self.redis.client.set("quran-meta:total_words_raw", total_words)
#             self.redis.client.set("quran-meta:loaded_at", datetime.now().isoformat())
#             self.redis.client.set("quran-meta:version", "1.0")
            
#             print("=" * 60)
#             print(f"✅ Successfully loaded to Redis!")
#             print(f"   Total entries: {total_words}")
#             print(f"   Actual words: {actual_words} (excluding ayah numbers)")
#             print(f"   Memory used: ~{actual_words * 50 / 1024 / 1024:.2f} MB")
#             print("=" * 60)
            
#             # Verify random samples
#             print("🔍 Verifying samples...")
#             test_cases = [
#                 (1, "1:1:1", "بِسْمِ"),
#                 (1, "1:1:2", "ٱللَّهِ"),
#                 (1, "1:2:1", "ٱلْحَمْدُ"),
#             ]
            
#             all_passed = True
#             for surah_num, location, expected_prefix in test_cases:
#                 key = f"quran-q:{surah_num}"
#                 value = self.redis.client.get(key)
#                 if value:
#                     try:
#                         surah_json = json.loads(value)
#                         word_data = surah_json.get(location)
#                         if word_data:
#                             text = word_data.get("text")
#                             if expected_prefix in text or text in expected_prefix:
#                                 print(f"   ✅ {location} = {text}")
#                             else:
#                                 print(f"   ⚠️ {location} = {text} (expected: {expected_prefix})")
#                                 all_passed = False
#                         else:
#                             print(f"   ❌ {location} not found in {key}!")
#                             all_passed = False
#                     except Exception as e:
#                         print(f"   ❌ Error parsing {key}: {e}")
#                         all_passed = False
#                 else:
#                     print(f"   ❌ {key} not found!")
#                     all_passed = False
            
#             if all_passed:
#                 print("✅ All verification tests passed!")
            
#             return True
            
#         except Exception as e:
#             print(f"❌ Error loading Quran data: {e}")
#             import traceback
#             traceback.print_exc()
#             return False
    
#     async def get_word(self, surah: int, ayah: int, word_index: int) -> Optional[str]:
#         """
#         ✅ LAZY LOADING: Get word with auto-load if needed
        
#         Fast word lookup from Redis:
#         1. Check if surah in cache
#         2. If not, load from Supabase (lazy load!)
#         3. Return word
        
#         Args:
#             surah: Surah number (1-114)
#             ayah: Ayah number (1-286)
#             word_index: Word index (1-based)
        
#         Returns:
#             Arabic text or None if not found
        
#         Example:
#             >>> await get_word(1, 1, 1)
#             'بِسْمِ'
#         """
#         if not self.redis.is_available():
#             return None
        
#         # ✅ LAZY LOAD: Ensure surah is in cache
#         await self.ensure_surah_loaded(surah)
        
#         try:
#             key = f"quran-q:{surah}"
#             value = self.redis.client.get(key)
            
#             if not value:
#                 return None
            
#             surah_data = json.loads(value)
#             location = f"{surah}:{ayah}:{word_index}"
#             word_data = surah_data.get(location)
            
#             return word_data.get("text") if word_data else None
#         except Exception as e:
#             print(f"❌ Error getting word {surah}:{ayah}:{word_index}: {e}")
#             return None
    
#     async def get_ayah_words(self, surah: int, ayah: int, word_count: int) -> list[str]:
#         """
#         ✅ LAZY LOADING: Get all words for an ayah with auto-load
        
#         Reads from surah-based JSON (single GET operation)
#         Auto-loads surah from Supabase if not in cache
        
#         Args:
#             surah: Surah number (1-114)
#             ayah: Ayah number (1-286)
#             word_count: Number of words in ayah
        
#         Returns:
#             List of Arabic words
        
#         Example:
#             >>> await get_ayah_words(1, 1, 4)
#             ['بِسْمِ', 'ٱللَّهِ', 'ٱلرَّحْمَـٰنِ', 'ٱلرَّحِيمِ']
#         """
#         if not self.redis.is_available():
#             return []
        
#         # ✅ LAZY LOAD: Ensure surah is in cache
#         await self.ensure_surah_loaded(surah)
        
#         try:
#             key = f"quran-q:{surah}"
#             value = self.redis.client.get(key)
            
#             if not value:
#                 return [''] * word_count
            
#             surah_data = json.loads(value)
#             words = []
            
#             for i in range(1, word_count + 1):
#                 location = f"{surah}:{ayah}:{i}"
#                 word_data = surah_data.get(location)
#                 words.append(word_data.get("text", "") if word_data else "")
            
#             return words
#         except Exception as e:
#             print(f"❌ Error getting ayah words {surah}:{ayah}: {e}")
#             return [''] * word_count
    
#     def get_surah_data(self, surah: int) -> Dict[str, Any]:
#         """
#         ✅ NEW: Get entire surah data as dict
        
#         Args:
#             surah: Surah number (1-114)
        
#         Returns:
#             Dict with all words: {"1:1:1": {"text": "..."}, ...}
#         """
#         if not self.redis.is_available():
#             return {}
        
#         try:
#             key = f"quran-q:{surah}"
#             value = self.redis.client.get(key)
            
#             if not value:
#                 return {}
            
#             return json.loads(value)
#         except Exception as e:
#             print(f"❌ Error getting surah {surah}: {e}")
#             return {}
    
#     def clear_cache(self) -> bool:
#         """Clear all Quran data from Redis"""
#         if not self.redis.is_available():
#             return False
        
#         print("🗑️ Clearing Quran cache from Redis...")
        
#         # ✅ Delete all quran-q:* keys (now only 114 keys)
#         pattern = "quran-q:*"
#         keys = self.redis.client.keys(pattern)
        
#         if keys:
#             self.redis.client.delete(*keys)
#             print(f"   Deleted {len(keys)} surah keys")
        
#         # Delete metadata
#         self.redis.client.delete("quran-meta:total_words")
#         self.redis.client.delete("quran-meta:total_words_raw")
#         self.redis.client.delete("quran-meta:loaded_at")
#         self.redis.client.delete("quran-meta:version")
        
#         print(f"✅ Cache cleared ({total_deleted} keys)")
#         return True
    
#     async def reload_cache(self) -> bool:
#         """Force reload Quran data"""
#         print("🔄 Reloading Quran cache...")
#         self.clear_cache()
#         return await self.load_quran_to_redis()
    
#     def get_stats(self) -> dict:
#         """Get cache statistics"""
#         if not self.redis.is_available():
#             return {"available": False}
        
#         total_words = self.redis.client.get("quran-meta:total_words")
#         total_raw = self.redis.client.get("quran-meta:total_words_raw")
#         loaded_at = self.redis.client.get("quran-meta:loaded_at")
#         version = self.redis.client.get("quran-meta:version")
        
#         # Redis client has decode_responses=True, so values are already strings
#         return {
#             "available": True,
#             "total_words": int(total_words) if total_words else 0,
#             "total_words_raw": int(total_raw) if total_raw else 0,
#             "loaded_at": loaded_at if loaded_at else None,
#             "version": version if version else None,
#         }
