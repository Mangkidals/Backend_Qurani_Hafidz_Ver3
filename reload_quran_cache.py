"""
Script to force reload Quran cache from Supabase to Redis
"""
import asyncio
from app.redis_client import redis_client
from app.supabase_client import supabase_client
from app.core.quran_preloader import QuranPreloader

async def main():
    print("=" * 60)
    print("🔄 FORCE RELOAD QURAN CACHE")
    print("=" * 60)
    
    preloader = QuranPreloader(redis_client, supabase_client)
    
    # Clear existing cache
    print("\n🗑️ Clearing existing cache...")
    preloader.clear_cache()
    
    # Reload from Supabase
    print("\n📖 Reloading from Supabase...")
    success = await preloader.load_quran_to_redis()
    
    if success:
        print("\n✅ Cache reload successful!")
        
        # Show stats
        stats = preloader.get_stats()
        print("\n📊 Cache Statistics:")
        print(f"   Total words: {stats.get('total_words', 'N/A')}")
        print(f"   Loaded at: {stats.get('loaded_at', 'N/A')}")
        
        # Test samples
        print("\n🔍 Testing samples:")
        test_words = [
            (1, 1, 1, "بِسْمِ"),
            (1, 1, 2, "ٱللَّهِ"),
            (1, 2, 1, "ٱلْحَمْدُ"),
            (1, 7, 6, "ٱلضَّآلِّينَ"),  # Last word of Al-Fatihah
        ]
        
        for surah, ayah, word, expected in test_words:
            result = preloader.get_word(surah, ayah, word)
            status = "✅" if result else "❌"
            print(f"   {status} {surah}:{ayah}:{word} = {result} (expected: {expected})")
        
        # Count total words in Surah 1
        surah_1_data = preloader.get_surah_data(1)
        print(f"\n📖 Surah 1 (Al-Fatihah) has {len(surah_1_data)} words")
        
    else:
        print("\n❌ Cache reload failed!")

if __name__ == "__main__":
    asyncio.run(main())
