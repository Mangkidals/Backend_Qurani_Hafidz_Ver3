# app/services/constants.py
"""
Constants for Redis and other services
"""

# TTL Values (in seconds)
TTL_1_DAY = 86400
TTL_7_DAYS = 86400 * 7

# Default TTL for all session data
SESSION_TTL = TTL_1_DAY

# Key suffixes
KEY_QURAN_DATA = "-q"      # Quran word data
KEY_RECITATION = "-r"      # Recitation status
KEY_SESSION_META = "-s"    # Session metadata

# Status codes for recitation
STATUS_UNREAD = 0      # belum dibaca - abu-abu
STATUS_MISMATCHED = 1  # salah/gagal - merah
STATUS_CLOSE = 2       # hampir benar - hijau muda
STATUS_MATCHED = 3     # benar/sukses - hijau
STATUS_PROCESSING = 4  # sedang diproses - biru

# Status string mappings
STATUS_STRING_TO_CODE = {
    "matched": STATUS_MATCHED,
    "correct": STATUS_MATCHED,
    "close": STATUS_CLOSE,
    "almost": STATUS_CLOSE,
    "mismatched": STATUS_MISMATCHED,
    "incorrect": STATUS_MISMATCHED,
    "wrong": STATUS_MISMATCHED,
    "pending": STATUS_UNREAD,
    "unread": STATUS_UNREAD,
    "skipped": STATUS_MISMATCHED,
    "processing": STATUS_PROCESSING,
}

STATUS_CODE_TO_STRING = {
    STATUS_UNREAD: "pending",
    STATUS_MISMATCHED: "mismatched",
    STATUS_CLOSE: "close",
    STATUS_MATCHED: "matched",
    STATUS_PROCESSING: "processing",
}
