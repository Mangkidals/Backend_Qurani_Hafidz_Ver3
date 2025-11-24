"""
Status Helper - Simple status utilities for word/verse evaluation
Converts similarity scores to simple status values: "benar" or "salah"
"""

def get_word_status(similarity: float, threshold: float = 0.55) -> str:
    """
    Convert similarity score to simple status
    
    Args:
        similarity: Similarity score (0.0 to 1.0)
        threshold: Minimum score for "benar" (default 0.55 = 55%)
    
    Returns:
        "benar" if similarity >= threshold
        "salah" if similarity < threshold
    """
    return "benar" if similarity >= threshold else "salah"


def calculate_accuracy(benar_count: int, salah_count: int) -> dict:
    """
    Calculate accuracy statistics
    
    Args:
        benar_count: Number of correct words
        salah_count: Number of incorrect words
    
    Returns:
        dict with benar, salah, total, and accuracy percentage
    """
    total = benar_count + salah_count
    accuracy = (benar_count / total * 100) if total > 0 else 0.0
    
    return {
        "benar": benar_count,
        "salah": salah_count,
        "total": total,
        "accuracy": round(accuracy, 2)
    }


def get_status_color(status: str) -> str:
    """
    Get UI color code for status
    
    Args:
        status: "benar" or "salah"
    
    Returns:
        Color code for UI display
    """
    return "green" if status == "benar" else "red"


def status_to_frontend_enum(status: str) -> str:
    """
    Convert backend status to frontend WordStatus enum
    
    Args:
        status: "benar" or "salah"
    
    Returns:
        "matched" for benar, "mismatched" for salah
    """
    return "matched" if status == "benar" else "mismatched"


def frontend_enum_to_status(enum_value: str) -> str:
    """
    Convert frontend WordStatus enum to backend status
    
    Args:
        enum_value: "matched" or "mismatched"
    
    Returns:
        "benar" or "salah"
    """
    return "benar" if enum_value == "matched" else "salah"


# Constants
STATUS_BENAR = "benar"
STATUS_SALAH = "salah"
DEFAULT_THRESHOLD = 0.55  # 55% minimum for correct

# Status mapping
STATUS_MAP = {
    "benar": {"color": "green", "frontend": "matched", "emoji": "✅"},
    "salah": {"color": "red", "frontend": "mismatched", "emoji": "❌"}
}
