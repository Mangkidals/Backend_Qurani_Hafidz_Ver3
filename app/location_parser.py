"""
Location Format Parser
Format: surah:ayat:word (1-based indexing)

IMPORTANT: Database uses 1-based indexing for words!
- Word 1 = first word in ayah
- Word 0 = special case (start of ayah, before first word)

Examples:
    1:1:1 = Surah 1, Ayah 1, Word 1 (first word "بِسْمِ")
    1:1:0 = Surah 1, Ayah 1, Word 0 (start of ayah, before first word)
    2:50:1 = Surah 2, Ayah 50, Word 1 (first word of ayah 50)

Setoran Modes:
    - surat: Recite specific surah (location format: surah:ayah:word)
    - juz: Recite specific juz (1-30), location derived from juz start point
    - halaman: Recite specific page (1-604), location derived from page first word
"""

from typing import Dict, Optional, Literal
from dataclasses import dataclass

# Type alias for setoran modes
SetoranMode = Literal["surat", "juz", "halaman"]


@dataclass
class Location:
    """Location in Quran: surah:ayat:word (1-based indexing)"""
    surah: int
    ayah: int
    word: int  # 1-based! word=1 is first word, word=0 is start of ayah
    setoran_mode: Optional[SetoranMode] = None  # 'surat', 'juz', or 'halaman'
    setoran_ke: Optional[int] = None  # Which surah/juz/page number
    
    def __str__(self) -> str:
        return f"{self.surah}:{self.ayah}:{self.word}"
    
    def to_dict(self) -> Dict:
        result = {
            "surah": self.surah,
            "ayah": self.ayah,
            "word": self.word,
            "location_str": str(self)
        }
        if self.setoran_mode:
            result["setoran_mode"] = self.setoran_mode
        if self.setoran_ke:
            result["setoran_ke"] = self.setoran_ke
        return result
    
    def get_setoran_description(self) -> str:
        """Get human-readable description of setoran"""
        if self.setoran_mode == "surat":
            return f"Surat {self.setoran_ke or self.surah}"
        elif self.setoran_mode == "juz":
            return f"Juz {self.setoran_ke}"
        elif self.setoran_mode == "halaman":
            return f"Halaman {self.setoran_ke}"
        else:
            return f"Surat {self.surah}"
    
    @property
    def is_at_start(self) -> bool:
        """Check if at start of ayah (word=0)"""
        return self.word == 0
    
    @property
    def is_first_word(self) -> bool:
        """Check if at first word (word=1)"""
        return self.word == 1
    
    @property
    def word_index_0based(self) -> int:
        """
        Convert 1-based word to 0-based index for internal processing
        
        Returns:
            - word=0 → index=-1 (before first word)
            - word=1 → index=0 (first word)
            - word=2 → index=1 (second word)
        """
        return self.word - 1
    
    @classmethod
    def from_string(cls, location_str: str) -> "Location":
        """
        Parse location string to Location object
        
        Args:
            location_str: Format "surah:ayat:word" (e.g., "2:50:3")
        
        Returns:
            Location object
        
        Raises:
            ValueError: If format invalid or values out of range
        
        Examples:
            >>> Location.from_string("1:1:1")
            Location(surah=1, ayah=1, word=1)
            
            >>> Location.from_string("2:50:0")
            Location(surah=2, ayah=50, word=0)
        """
        try:
            parts = location_str.strip().split(":")
            if len(parts) != 3:
                raise ValueError(
                    f"Invalid format. Expected 'surah:ayat:word', got '{location_str}'"
                )
            
            surah = int(parts[0])
            ayah = int(parts[1])
            word = int(parts[2])
            
            # Validate ranges
            if not (1 <= surah <= 114):
                raise ValueError(
                    f"Invalid surah: {surah}. Must be between 1-114"
                )
            if ayah < 1:
                raise ValueError(
                    f"Invalid ayah: {ayah}. Must be >= 1"
                )
            if word < 0:
                raise ValueError(
                    f"Invalid word: {word}. Must be >= 0 (0=start of ayah)"
                )
            
            return cls(surah=surah, ayah=ayah, word=word)
            
        except (ValueError, IndexError) as e:
            raise ValueError(
                f"Failed to parse location '{location_str}': {str(e)}"
            )
    
    @classmethod
    def from_session(cls, session: Dict) -> "Location":
        """Create Location from session dict"""
        # Session might use different field names
        word = session.get("word", session.get("position", 0))
        
        return cls(
            surah=session.get("surah", 1),
            ayah=session.get("current_ayah", 1),
            word=word
        )
    
    @classmethod
    def from_components(
        cls, 
        surah: int, 
        ayah: int = 1, 
        word: int = 0,
        setoran_mode: Optional[SetoranMode] = None,
        setoran_ke: Optional[int] = None
    ) -> "Location":
        """
        Create Location from individual components
        
        Args:
            surah: Surah number (1-114)
            ayah: Ayah number (1-N)
            word: Word index (0-N, where 0=start of ayah, 1=first word)
            setoran_mode: Optional setoran mode ('surat', 'juz', 'halaman')
            setoran_ke: Optional setoran target (surah/juz/page number)
        """
        return cls(
            surah=surah, 
            ayah=ayah, 
            word=word,
            setoran_mode=setoran_mode,
            setoran_ke=setoran_ke
        )


class LocationParser:
    """Helper class for parsing and validating locations"""
    
    @staticmethod
    def parse(location_input: any) -> Optional[Location]:
        """
        Parse location from various input types
        
        Args:
            location_input: Can be:
                - String: "2:50:3"
                - Dict: {"surah": 2, "ayah": 50, "word": 3}
                - Dict with "location": {"location": "2:50:3"}
                - Int: 2 (treated as surah 2, ayah 1, word 0)
        
        Returns:
            Location object or None if invalid
        """
        try:
            if isinstance(location_input, str):
                return Location.from_string(location_input)
            
            elif isinstance(location_input, dict):
                # Check if dict has "location" key
                if "location" in location_input:
                    return Location.from_string(location_input["location"])
                
                # Check if dict has surah/ayah/word keys
                if "surah" in location_input:
                    surah_val = location_input.get("surah")
                    ayah_val = location_input.get("ayah")
                    word_val = location_input.get("word", location_input.get("position", 0))
                    
                    # ✅ Validate surah is not None
                    if surah_val is None:
                        print("⚠️ LocationParser: surah is None")
                        return None
                    
                    # Convert to int with defaults
                    try:
                        surah = int(surah_val)
                        ayah = int(ayah_val) if ayah_val is not None else 1
                        word = int(word_val) if word_val is not None else 0
                        
                        return Location.from_components(
                            surah=surah,
                            ayah=ayah,
                            word=word
                        )
                    except (ValueError, TypeError) as e:
                        print(f"⚠️ LocationParser: conversion error - {e}")
                        return None
            
            elif isinstance(location_input, int):
                # Treat as surah number only
                return Location.from_components(surah=location_input)
            
            return None
            
        except (ValueError, KeyError, TypeError) as e:
            print(f"⚠️ LocationParser.parse() exception: {e}")
            return None
    
    @staticmethod
    def validate_location(location: Location, ayah_word_count: Optional[int] = None) -> Dict:
        """
        Validate location
        
        Args:
            location: Location to validate
            ayah_word_count: Total words in ayah (optional, for validation)
        
        Returns:
            Dict with validation result:
                {
                    "valid": bool,
                    "error": str (if invalid),
                    "warnings": List[str]
                }
        """
        result = {
            "valid": True,
            "error": None,
            "warnings": []
        }
        
        # Check word range if ayah word count is provided
        if ayah_word_count is not None and location.word > ayah_word_count:
            result["valid"] = False
            result["error"] = (
                f"Word {location.word} exceeds ayah {location.ayah} "
                f"total words ({ayah_word_count})"
            )
            return result
        
        # Warnings (non-blocking)
        if location.word > 50:
            result["warnings"].append(
                f"Word {location.word} is unusually high. "
                "Most ayahs have < 50 words."
            )
        
        return result


# =====================================================
# TESTS
# =====================================================

def test_location_parser():
    """Test cases for LocationParser"""
    
    print("[TEST] Testing Location Parser (1-based indexing)...\n")
    
    # Test 1: Parse string format (1-based)
    loc = Location.from_string("1:1:1")
    assert loc.surah == 1
    assert loc.ayah == 1
    assert loc.word == 1
    assert loc.word_index_0based == 0  # Convert to 0-based
    assert str(loc) == "1:1:1"
    print("[PASS] Test 1: Parse '1:1:1' (first word, 1-based)")
    
    # Test 2: Parse start of ayah (word=0)
    loc = Location.from_string("2:50:0")
    assert loc.surah == 2
    assert loc.ayah == 50
    assert loc.word == 0
    assert loc.is_at_start == True
    assert loc.word_index_0based == -1  # Before first word
    print("[PASS] Test 2: Parse '2:50:0' (start of ayah)")
    
    # Test 3: Parse dict with location key
    loc = LocationParser.parse({"location": "36:5:3"})
    assert loc.surah == 36
    assert loc.ayah == 5
    assert loc.word == 3
    assert loc.word_index_0based == 2  # 3rd word -> index 2
    print("[PASS] Test 3: Parse dict with location key")
    
    # Test 4: Parse dict with components
    loc = LocationParser.parse({"surah": 1, "ayah": 1, "word": 1})
    assert str(loc) == "1:1:1"
    print("[PASS] Test 4: Parse dict with components")
    
    # Test 5: Parse int (backward compatibility)
    loc = LocationParser.parse(114)
    assert loc.surah == 114
    assert loc.ayah == 1
    assert loc.word == 0  # Start of ayah
    print("[PASS] Test 5: Parse int (backward compatibility)")
    
    # Test 6: Invalid format
    try:
        Location.from_string("invalid")
        assert False, "Should raise ValueError"
    except ValueError:
        print("[PASS] Test 6: Invalid format raises error")
    
    # Test 7: Out of range surah
    try:
        Location.from_string("115:1:1")
        assert False, "Should raise ValueError"
    except ValueError as e:
        assert "Invalid surah" in str(e)
        print("[PASS] Test 7: Out of range surah")
    
    # Test 8: Validate word count
    loc = Location.from_string("1:1:3")
    validation = LocationParser.validate_location(loc, ayah_word_count=5)
    assert validation["valid"] == True
    print("[PASS] Test 8: Validate word within range")
    
    # Test 9: Word exceeds ayah
    loc = Location.from_string("1:1:10")
    validation = LocationParser.validate_location(loc, ayah_word_count=5)
    assert validation["valid"] == False
    assert "exceeds" in validation["error"]
    print("[PASS] Test 9: Detect word exceeding ayah")
    
    print("\n[PASS] All tests passed! Location parser using 1-based indexing.\n")


if __name__ == "__main__":
    test_location_parser()
