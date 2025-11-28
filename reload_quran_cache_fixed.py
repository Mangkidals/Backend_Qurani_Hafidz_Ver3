"""
Force reload Quran cache with FIXED version (with pagination)
"""
import sys
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

import asyncio
from app.redis_client import redis_client
from app.supabase_client import supabase_client
from app.core.quran_preloader_fixed import QuranPreloaderFixed

async def main():
    print("=" * 60)
    print("FORCE RELOAD QURAN CACHE (FIXED VERSION)")
    print("=" * 60)
    print()
    
    preloader = QuranPreloaderFixed(redis_client, supabase_client)
    
    # Check Redis
    if not redis_client.is_available():
        print("[ERROR] Redis not available!")
        print("  Make sure Redis is running and REDIS_URL is set in .env")
        return
    
    print("[OK] Redis connected")
    print()
    
    # Ask for confirmation
    print("This will:")
    print("  1. Clear existing Quran cache")
    print("  2. Reload all 114 surahs from Supabase (with pagination)")
    print("  3. Verify completeness")
    print()
    
    confirm = input("Continue? (yes/no): ").lower()
    if confirm not in ['yes', 'y']:
        print("Cancelled")
        return
    
    print()
    
    # Clear cache
    print("Step 1: Clearing existing cache...")
    preloader.clear_cache()
    print()
    
    # Reload
    print("Step 2: Reloading from Supabase...")
    print()
    success = await preloader.load_quran_to_redis(force_reload=True)
    
    print()
    
    if success:
        print("=" * 60)
        print("[SUCCESS] Cache reload complete!")
        print("=" * 60)
        
        # Show stats
        stats = preloader.get_stats()
        print()
        print("Statistics:")
        print(f"  Total words: {stats.get('total_words', 'N/A')}")
        print(f"  Loaded at: {stats.get('loaded_at', 'N/A')}")
        print(f"  Version: {stats.get('version', 'N/A')}")
        print(f"  Load time: {stats.get('load_time_seconds', 'N/A')}s")
        print()
        
        # Test samples
        print("Testing samples...")
        test_cases = [
            (1, 1, 1, "بِسْمِ"),
            (1, 1, 2, "ٱللَّهِ"),
            (2, 1, 1, "الٓمٓ"),  # Al-Baqarah
            (36, 1, 1, "يسٓ"),  # Ya-Sin
        ]
        
        all_ok = True
        for surah, ayah, word, expected in test_cases:
            result = await preloader.get_word(surah, ayah, word)
            if result and expected in result:
                print(f"  [OK] {surah}:{ayah}:{word} = {result}")
            else:
                print(f"  [FAIL] {surah}:{ayah}:{word} = {result} (expected: {expected})")
                all_ok = False
        
        print()
        
        if all_ok:
            print("[SUCCESS] All tests passed!")
        else:
            print("[WARNING] Some tests failed")
        
        print()
        print("Next step: Run verify_quran_cache.py to check completeness")
        
    else:
        print("=" * 60)
        print("[FAILED] Cache reload failed!")
        print("=" * 60)
        print("Check errors above for details")

if __name__ == "__main__":
    asyncio.run(main())
