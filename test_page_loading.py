"""
Test loading pages from existing database
"""
import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from app.text_alignment import TextAligner

async def test_page_loading():
    print("="*60)
    print("Testing Mushaf Page Loading")
    print("="*60)
    
    aligner = TextAligner()
    
    # Test loading page 1
    print("\n[TEST 1] Loading Page 1...")
    page1 = await aligner.get_mushaf_page(1)
    
    if page1.get('error'):
        print(f"[ERROR] {page1['error']}")
    else:
        print(f"[OK] Page {page1['page']}")
        print(f"  Total lines: {page1['total_lines']}")
        
        if page1['lines']:
            first_line = page1['lines'][0]
            print(f"  First line: {first_line['line_number']}")
            print(f"  Centered: {first_line['is_centered']}")
            print(f"  Words in first line: {len(first_line['words'])}")
            
            if first_line['words']:
                first_word = first_line['words'][0]
                print(f"  First word: {first_word['text']} (ID: {first_word['id']})")
    
    # Test loading page 2
    print("\n[TEST 2] Loading Page 2...")
    page2 = await aligner.get_mushaf_page(2)
    
    if page2.get('error'):
        print(f"[ERROR] {page2['error']}")
    else:
        print(f"[OK] Page {page2['page']}")
        print(f"  Total lines: {page2['total_lines']}")
        total_words = sum(len(line['words']) for line in page2['lines'])
        print(f"  Total words: {total_words}")
    
    # Test caching
    print("\n[TEST 3] Testing Cache...")
    page1_again = await aligner.get_mushaf_page(1)
    print("[OK] Cache working!" if "[Cache HIT]" in str(page1_again) else "[INFO] Loading from DB")
    
    # Test prefetching
    print("\n[TEST 4] Prefetching pages 3-5...")
    await aligner.prefetch_mushaf_pages([3, 4, 5])
    print("[OK] Prefetch completed")
    
    print("\n" + "="*60)
    print("All Tests Completed!")
    print("="*60)

if __name__ == "__main__":
    asyncio.run(test_page_loading())
