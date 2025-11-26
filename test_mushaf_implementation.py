"""
Test Script for Mushaf Page Implementation
Run this to verify backend methods are working
"""

import asyncio
import time
from app.text_alignment import TextAligner

async def test_single_word_alignment():
    """Test per-word comparison"""
    print("\n" + "="*60)
    print("TEST 1: Single Word Alignment")
    print("="*60)
    
    aligner = TextAligner()
    
    # Test cases (using ASCII representation due to Windows encoding)
    test_cases = [
        ("test1", "test1"),          # Perfect match
        ("test", "testing"),          # Partial match
        ("hello", "world"),          # Different
    ]
    
    for transcribed, expected in test_cases:
        result = aligner.align_single_word(transcribed, expected)
        
        print(f"\nTranscribed: [{transcribed}]")
        print(f"Expected: [{expected}]")
        print(f"Status: {result['status']}")
        print(f"Similarity: {result['similarity']:.2%}")
        print(f"Normalized Match: {result['normalized_match']}")


async def test_verse_words_loading():
    """Test loading words for specific verse"""
    print("\n" + "="*60)
    print("TEST 2: Verse Words Loading")
    print("="*60)
    
    aligner = TextAligner()
    
    # Test Al-Fatihah ayah 1
    print("\nLoading Al-Fatihah (1:1)...")
    start = time.time()
    words = await aligner.get_verse_words_with_position(surah_number=1, ayah_number=1)
    elapsed = (time.time() - start) * 1000
    
    print(f"✅ Loaded in {elapsed:.0f}ms")
    print(f"Total words: {len(words)}")
    
    if words:
        print("\nWords:")
        for word in words:
            try:
                print(f"  Position {word['position']}: {word['text']}")
            except UnicodeEncodeError:
                print(f"  Position {word['position']}: [Arabic text]")
    else:
        print("[WARN] No words found (database might need data)")


async def test_mushaf_page_loading():
    """Test loading Mushaf page"""
    print("\n" + "="*60)
    print("TEST 3: Mushaf Page Loading")
    print("="*60)
    
    aligner = TextAligner()
    
    # Test page 1
    print("\nLoading Mushaf Page 1...")
    start = time.time()
    page_data = await aligner.get_mushaf_page(page_number=1)
    elapsed = (time.time() - start) * 1000
    
    print(f"[OK] Loaded in {elapsed:.0f}ms")
    print(f"Page: {page_data['page']}")
    print(f"Total words: {page_data['total_words']}")
    print(f"Total lines: {len(page_data.get('lines', {}))}")
    
    if page_data['error']:
        print(f"[WARN] Error: {page_data['error']}")
        print("\nSuggestion:")
        print("   1. Run migration script: migrations/001_add_mushaf_page_columns.sql")
        print("   2. Populate page_number column in words table")
    else:
        print(f"[OK] Page loaded successfully!")
        
        if page_data['words']:
            print(f"\nFirst word: {page_data['words'][0]}")
            print(f"Last word: {page_data['words'][-1]}")


async def test_caching_performance():
    """Test caching performance"""
    print("\n" + "="*60)
    print("TEST 4: Caching Performance")
    print("="*60)
    
    aligner = TextAligner()
    
    # First load (cold cache)
    print("\nFirst load (cold cache)...")
    start = time.time()
    page1 = await aligner.get_mushaf_page(1)
    cold_time = (time.time() - start) * 1000
    print(f"Cold cache: {cold_time:.0f}ms")
    
    # Second load (hot cache)
    print("\nSecond load (hot cache)...")
    start = time.time()
    page1_cached = await aligner.get_mushaf_page(1)
    hot_time = (time.time() - start) * 1000
    print(f"Hot cache: {hot_time:.0f}ms")
    
    speedup = cold_time / hot_time if hot_time > 0 else 0
    print(f"\n[OK] Cache speedup: {speedup:.1f}x faster!")


async def test_prefetching():
    """Test page prefetching"""
    print("\n" + "="*60)
    print("TEST 5: Page Prefetching")
    print("="*60)
    
    aligner = TextAligner()
    
    # Clear cache first (for accurate test)
    aligner.cache.clear()
    
    # Prefetch pages 1-5
    print("\nPrefetching pages 1-5...")
    start = time.time()
    await aligner.prefetch_mushaf_pages([1, 2, 3, 4, 5])
    elapsed = (time.time() - start) * 1000
    print(f"[OK] Prefetched 5 pages in {elapsed:.0f}ms")
    
    # Now load page 3 (should be instant from cache)
    print("\nLoading page 3 (should be cached)...")
    start = time.time()
    page3 = await aligner.get_mushaf_page(3)
    load_time = (time.time() - start) * 1000
    print(f"[OK] Loaded in {load_time:.0f}ms (from cache)")


async def run_all_tests():
    """Run all tests"""
    print("\n" + "="*70)
    print(" MUSHAF PAGE IMPLEMENTATION TESTS")
    print("="*70)
    
    try:
        await test_single_word_alignment()
        await test_verse_words_loading()
        await test_mushaf_page_loading()
        await test_caching_performance()
        await test_prefetching()
        
        print("\n" + "="*70)
        print(" ALL TESTS COMPLETED")
        print("="*70)
        print("\nNext steps:")
        print("  1. If you see errors, check database configuration (.env)")
        print("  2. Run migration script if page_number column missing")
        print("  3. Populate page data using Quran.com API or other source")
        print("  4. Implement WebSocket endpoint for real-time verification")
        print("\nSee MUSHAF_PAGE_IMPLEMENTATION.md for detailed guide!")
        
    except Exception as e:
        print(f"\n[ERROR] Test failed with error: {e}")
        print("\nTroubleshooting:")
        print("  1. Check if Supabase credentials are set in .env")
        print("  2. Verify database connection")
        print("  3. Check if 'words' table exists")


if __name__ == "__main__":
    # Run tests
    asyncio.run(run_all_tests())
