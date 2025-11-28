"""
Script to verify Quran cache completeness in Redis
Checks for missing ayahs and words
"""
import sys
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

import json
from app.redis_client import redis_client

# Expected ayah counts per surah (from Quran standard)
AYAH_COUNTS = [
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

print("=" * 60)
print("VERIFYING QURAN CACHE COMPLETENESS")
print("=" * 60)

if not redis_client.is_available():
    print("[ERROR] Redis not available!")
    exit(1)

print("[OK] Redis connected\n")

# Check all surahs
missing_surahs = []
incomplete_surahs = []
complete_surahs = []

for surah in range(1, 115):
    key = f"quran-q:{surah}"
    data = redis_client.client.get(key)
    
    if not data:
        missing_surahs.append(surah)
        print(f"[MISSING] Surah {surah} - Not in cache")
        continue
    
    # Parse data
    try:
        surah_data = json.loads(data)
        
        # Count ayahs
        ayahs_found = set()
        for location in surah_data.keys():
            parts = location.split(':')
            if len(parts) >= 2:
                ayah = int(parts[1])
                ayahs_found.add(ayah)
        
        expected_ayahs = AYAH_COUNTS[surah - 1]
        found_ayahs = len(ayahs_found)
        total_words = len(surah_data)
        
        if found_ayahs < expected_ayahs:
            incomplete_surahs.append({
                'surah': surah,
                'expected': expected_ayahs,
                'found': found_ayahs,
                'missing': expected_ayahs - found_ayahs,
                'words': total_words
            })
            print(f"[INCOMPLETE] Surah {surah}: {found_ayahs}/{expected_ayahs} ayahs ({total_words} words)")
            
            # Show missing ayahs
            missing_ayah_nums = set(range(1, expected_ayahs + 1)) - ayahs_found
            if len(missing_ayah_nums) <= 10:
                print(f"            Missing ayahs: {sorted(missing_ayah_nums)}")
        else:
            complete_surahs.append(surah)
            if surah % 20 == 0:  # Show progress every 20 surahs
                print(f"[OK] Surah {surah}: {found_ayahs} ayahs ({total_words} words)")
    
    except Exception as e:
        print(f"[ERROR] Surah {surah}: {e}")
        incomplete_surahs.append({
            'surah': surah,
            'error': str(e)
        })

print()
print("=" * 60)
print("SUMMARY")
print("=" * 60)
print(f"Complete surahs: {len(complete_surahs)}/114")
print(f"Missing surahs: {len(missing_surahs)}")
print(f"Incomplete surahs: {len(incomplete_surahs)}")
print()

if missing_surahs:
    print("[MISSING SURAHS]")
    print(f"  {missing_surahs}")
    print()

if incomplete_surahs:
    print("[INCOMPLETE SURAHS]")
    for item in incomplete_surahs:
        if 'error' in item:
            print(f"  Surah {item['surah']}: Error - {item['error']}")
        else:
            print(f"  Surah {item['surah']}: {item['found']}/{item['expected']} ayahs (missing {item['missing']})")
    print()

if len(complete_surahs) == 114:
    print("[SUCCESS] All 114 surahs are complete!")
else:
    print(f"[WARNING] {114 - len(complete_surahs)} surahs need attention")
    print()
    print("ACTION: Run reload_quran_cache.py to fix missing/incomplete data")

print("=" * 60)
