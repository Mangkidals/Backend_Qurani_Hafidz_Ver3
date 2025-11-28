"""
Quick script to check Redis keys status
"""
import sys
import os

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

from app.redis_client import redis_client

print("=" * 60)
print("CHECKING REDIS KEYS")
print("=" * 60)

if not redis_client.is_available():
    print("[ERROR] Redis not available!")
    print("   Make sure Redis is running and REDIS_URL is set in .env")
    exit(1)

print("[OK] Redis connection OK")
print()

# Check Quran cache keys
quran_keys = redis_client.client.keys('quran-q:*')
print(f"Quran Cache Keys (quran-q:*): {len(quran_keys)}")
if quran_keys:
    print(f"   Sample: {quran_keys[:3]}")
    # Check content of first key
    sample_key = quran_keys[0]
    sample_data = redis_client.client.get(sample_key)
    if sample_data:
        import json
        data = json.loads(sample_data)
        print(f"   {sample_key} has {len(data)} words")
else:
    print("   ⚠️ NO QURAN CACHE FOUND!")
    print("   → Need to run: python reload_quran_cache.py")

print()

# Check session keys
session_keys = redis_client.client.keys('*-s')
print(f"👤 Session Keys (*-s): {len(session_keys)}")
if session_keys:
    print(f"   Sample: {session_keys[:3]}")

print()

# Check result keys
result_keys = redis_client.client.keys('*-result:*')
print(f"📝 Result Keys (*-result:*): {len(result_keys)}")
if result_keys:
    print(f"   Sample: {result_keys[:3]}")

print()

# Check old format keys (if any)
old_q_keys = redis_client.client.keys('q:*')
print(f"⚠️ Old Format Keys (q:*): {len(old_q_keys)}")
if old_q_keys:
    print(f"   Sample: {old_q_keys[:3]}")
    print("   → These should be per-session (session_id-result:*)")

print()
print("=" * 60)
print("SUMMARY:")
print("=" * 60)
print(f"✅ Quran Cache (quran-q:*): {len(quran_keys)} keys")
print(f"✅ Sessions (*-s): {len(session_keys)} keys")
print(f"✅ Results (*-result:*): {len(result_keys)} keys")
print(f"⚠️ Old Format (q:*): {len(old_q_keys)} keys")
print()

if len(quran_keys) == 0:
    print("⚠️ ACTION REQUIRED:")
    print("   Quran cache is empty! Run:")
    print("   python reload_quran_cache.py")
elif len(quran_keys) < 114:
    print("⚠️ WARNING:")
    print(f"   Only {len(quran_keys)}/114 surahs in cache")
    print("   Expected 114 surahs. Consider reloading.")
else:
    print("✅ Quran cache is complete!")
