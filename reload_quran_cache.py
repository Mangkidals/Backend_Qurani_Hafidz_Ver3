"""
Script to force reload Quran cache from Supabase to Redis

Redis Key Structure:
- quran-q:{surah}  : JSON dengan semua kata dalam surah
- quran-meta:*     : Metadata (loaded_at, total_words, version)
"""
import asyncio
import sys

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

from app.redis_client import redis_client
from app.core.quran_preloader_fixed import QuranPreloaderFixed

async def main():
    print("=" * 60)
    print("FORCE RELOAD QURAN CACHE")
    print("=" * 60)
    
    if not redis_client.is_available():
        print("[ERROR] Redis not available!")
        return
    
    # QuranPreloaderFixed uses httpx directly (no supabase-py needed)
    preloader = QuranPreloaderFixed(redis_client)
    
    # Clear existing cache
    print("\n[1] Clearing existing cache...")
    preloader.clear_cache()
    
    # Reload from Supabase (force_reload=True)
    print("\n[2] Loading from Supabase...")
    success = await preloader.load_quran_to_redis(force_reload=True)
    
    if success:
        print("\n[OK] Cache reload successful!")
        
        # Show stats
        stats = preloader.get_stats()
        print("\n[3] Cache Statistics:")
        print(f"   Total words: {stats.get('total_words', 'N/A')}")
        print(f"   Loaded at: {stats.get('loaded_at', 'N/A')}")
        print(f"   Version: {stats.get('version', 'N/A')}")
        
        # Test samples
        print("\n[4] Testing samples:")
        test_words = [
            (1, 1, 1, "بِسْمِ"),
            (1, 1, 2, "ٱللَّهِ"),
            (1, 2, 1, "ٱلْحَمْدُ"),
        ]
        
        for surah, ayah, word, expected in test_words:
            result = await preloader.get_word(surah, ayah, word)
            status = "[OK]" if result else "[FAIL]"
            print(f"   {status} {surah}:{ayah}:{word} = {result}")
        
    else:
        print("\n[ERROR] Cache reload failed!")

if __name__ == "__main__":
    asyncio.run(main())
