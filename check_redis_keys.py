"""
Check Redis keys status

Key Format (LAZY LOADING per session):
- {session_id}-q : Quran data for that session (only the surah being recited)
- {session_id}-s : Session metadata (user, surah, status, etc.)
"""
import sys
import json

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

from app.redis_client import redis_client

print("=" * 60)
print("CHECKING REDIS KEYS")
print("=" * 60)

if not redis_client.is_available():
    print("[ERROR] Redis not available!")
    exit(1)

print("[OK] Redis connection OK")
print()

# Check session Quran data keys (*-q)
q_keys = redis_client.client.keys('*-q')
print(f"[Q] Session Quran Data (*-q): {len(q_keys)} keys")
if q_keys:
    for key in q_keys[:5]:
        data = redis_client.client.get(key)
        if data:
            parsed = json.loads(data)
            print(f"    {key}: {len(parsed)} words")

print()

# Check session metadata keys (*-s)
s_keys = redis_client.client.keys('*-s')
print(f"[S] Session Metadata (*-s): {len(s_keys)} keys")
if s_keys:
    for key in s_keys[:5]:
        data = redis_client.client.hgetall(key)
        if data:
            surah = data.get('surah', '?')
            status = data.get('status', '?')
            print(f"    {key}: surah={surah}, status={status}")

print()

# Check OLD format keys (should not exist)
old_quran_keys = redis_client.client.keys('quran-q:*')
old_result_keys = redis_client.client.keys('*-results:*')

if old_quran_keys:
    print(f"[!] OLD FORMAT (quran-q:*): {len(old_quran_keys)} keys - should be removed")
if old_result_keys:
    print(f"[!] OLD FORMAT (*-results:*): {len(old_result_keys)} keys - should be removed")

print()
print("=" * 60)
print("SUMMARY:")
print("=" * 60)
print(f"Session Quran (*-q): {len(q_keys)} keys")
print(f"Session Meta (*-s):  {len(s_keys)} keys")
if old_quran_keys or old_result_keys:
    print(f"[!] Old format keys found - consider cleanup")
print()
print("Note: Keys are created when user opens recite (LAZY LOADING)")
