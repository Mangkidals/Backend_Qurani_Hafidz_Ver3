"""
Setoran Helper
Handles 3 types of setoran (recitation modes):
1. Surat (specific surah)
2. Juz (1-30)
3. Halaman (1-604 Mushaf Madinah pages)

Converts setoran type + ke → Location (surah:ayah:word)
"""

from typing import Optional, Dict, Tuple
from .location_parser import Location, SetoranMode
from .juz_location_helper import JuzLocationHelper
from .page_location_helper import PageLocationHelper


class SetoranHelper:
    """
    Helper to convert setoran parameters to Location
    
    Usage:
        helper = SetoranHelper()
        
        # Surat mode
        location = await helper.get_location("surat", 1)  # Surah 1, start from ayah 1
        
        # Juz mode
        location = await helper.get_location("juz", 15)  # Juz 15, start from its first ayah
        
        # Halaman mode
        location = await helper.get_location("halaman", 200)  # Page 200, start from first word
    """
    
    def __init__(self):
        self.juz_helper = JuzLocationHelper()
        self.page_helper = PageLocationHelper()
    
    async def get_location(
        self, 
        setoran_mode: SetoranMode, 
        ke: int,
        start_ayah: Optional[int] = None,
        start_word: Optional[int] = None
    ) -> Optional[Location]:
        """
        Get starting location based on setoran mode
        
        Args:
            setoran_mode: 'surat', 'juz', or 'halaman'
            ke: Which surah/juz/page number
            start_ayah: Optional specific ayah to start (for surat mode)
            start_word: Optional specific word to start (for all modes)
        
        Returns:
            Location object with setoran metadata
        
        Examples:
            # Surat 1 from beginning
            >>> await helper.get_location("surat", 1)
            Location(surah=1, ayah=1, word=0, setoran_mode="surat", setoran_ke=1)
            
            # Juz 15 from its start point
            >>> await helper.get_location("juz", 15)
            Location(surah=17, ayah=1, word=0, setoran_mode="juz", setoran_ke=15)
            
            # Page 200 from first word
            >>> await helper.get_location("halaman", 200)
            Location(surah=9, ayah=93, word=0, setoran_mode="halaman", setoran_ke=200)
        """
        
        if setoran_mode == "surat":
            return await self._get_surat_location(ke, start_ayah, start_word)
        
        elif setoran_mode == "juz":
            return await self._get_juz_location(ke, start_word)
        
        elif setoran_mode == "halaman":
            return await self._get_halaman_location(ke, start_word)
        
        else:
            print(f"[Error] Invalid setoran_mode: {setoran_mode}")
            return None
    
    async def _get_surat_location(
        self, 
        surah_number: int,
        start_ayah: Optional[int] = None,
        start_word: Optional[int] = None
    ) -> Optional[Location]:
        """Get location for surat mode"""
        
        if not (1 <= surah_number <= 114):
            print(f"[Error] Invalid surah number: {surah_number}. Must be 1-114.")
            return None
        
        ayah = start_ayah if start_ayah else 1
        word = start_word if start_word is not None else 0
        
        location = Location.from_components(
            surah=surah_number,
            ayah=ayah,
            word=word,
            setoran_mode="surat",
            setoran_ke=surah_number
        )
        
        print(f"[Setoran] Surat {surah_number} → {location}")
        return location
    
    async def _get_juz_location(
        self, 
        juz_number: int,
        start_word: Optional[int] = None
    ) -> Optional[Location]:
        """Get location for juz mode"""
        
        if not (1 <= juz_number <= 30):
            print(f"[Error] Invalid juz number: {juz_number}. Must be 1-30.")
            return None
        
        # Get juz start point (surah:ayah)
        base_location = self.juz_helper.get_juz_start_location(juz_number)
        if not base_location:
            return None
        
        # Override word if specified
        word = start_word if start_word is not None else 0
        
        location = Location.from_components(
            surah=base_location.surah,
            ayah=base_location.ayah,
            word=word,
            setoran_mode="juz",
            setoran_ke=juz_number
        )
        
        print(f"[Setoran] Juz {juz_number} → {location}")
        return location
    
    async def _get_halaman_location(
        self, 
        page_number: int,
        start_word: Optional[int] = None
    ) -> Optional[Location]:
        """Get location for halaman (page) mode"""
        
        if not (1 <= page_number <= 604):
            print(f"[Error] Invalid page number: {page_number}. Must be 1-604.")
            return None
        
        # Get page start point (surah:ayah:word from first word of page)
        base_location = await self.page_helper.get_location_from_page(page_number)
        if not base_location:
            print(f"[Error] Could not determine location for page {page_number}")
            return None
        
        # Override word if specified
        word = start_word if start_word is not None else base_location.word
        
        location = Location.from_components(
            surah=base_location.surah,
            ayah=base_location.ayah,
            word=word,
            setoran_mode="halaman",
            setoran_ke=page_number
        )
        
        print(f"[Setoran] Halaman {page_number} → {location}")
        return location
    
    async def get_setoran_info(
        self, 
        setoran_mode: SetoranMode, 
        ke: int
    ) -> Optional[Dict]:
        """
        Get detailed info about setoran
        
        Returns:
            {
                "setoran_mode": "juz",
                "ke": 15,
                "description": "Juz 15",
                "start_location": "17:1:0",
                "surah": 17,
                "ayah": 1,
                "surah_name": "Al-Isra",
                "total_ayahs": "..." (optional),
                "juz_range": {...} (for juz mode),
                "page_range": {...} (for halaman mode)
            }
        """
        
        location = await self.get_location(setoran_mode, ke)
        if not location:
            return None
        
        result = {
            "setoran_mode": setoran_mode,
            "ke": ke,
            "description": location.get_setoran_description(),
            "start_location": str(location),
            "surah": location.surah,
            "ayah": location.ayah,
            "word": location.word
        }
        
        # Add mode-specific details
        if setoran_mode == "juz":
            juz_info = await self.juz_helper.get_juz_info(ke)
            if juz_info:
                result.update({
                    "surah_name": juz_info.get("surah_name"),
                    "surah_name_arabic": juz_info.get("surah_name_arabic"),
                    "juz_range": self.juz_helper.get_juz_range(ke)
                })
        
        elif setoran_mode == "halaman":
            page_info = await self.page_helper.get_page_range(ke)
            if page_info:
                result.update({
                    "page_range": page_info
                })
        
        return result
    
    def validate_setoran(
        self, 
        setoran_mode: SetoranMode, 
        ke: int
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate setoran parameters
        
        Returns:
            (is_valid, error_message)
        
        Examples:
            >>> helper.validate_setoran("surat", 1)
            (True, None)
            
            >>> helper.validate_setoran("juz", 31)
            (False, "Invalid juz number: 31. Must be 1-30")
        """
        
        if setoran_mode == "surat":
            if not (1 <= ke <= 114):
                return False, f"Invalid surah number: {ke}. Must be 1-114."
        
        elif setoran_mode == "juz":
            if not (1 <= ke <= 30):
                return False, f"Invalid juz number: {ke}. Must be 1-30."
        
        elif setoran_mode == "halaman":
            if not (1 <= ke <= 604):
                return False, f"Invalid page number: {ke}. Must be 1-604 (Mushaf Madinah)."
        
        else:
            return False, f"Invalid setoran_mode: {setoran_mode}. Must be 'surat', 'juz', or 'halaman'."
        
        return True, None


# =====================================================
# TESTS
# =====================================================

async def test_setoran_helper():
    """Test cases for SetoranHelper"""
    
    print("[TEST] Testing Setoran Helper...\n")
    
    helper = SetoranHelper()
    
    # Test 1: Surat mode
    loc = await helper.get_location("surat", 1)
    assert loc.surah == 1
    assert loc.ayah == 1
    assert loc.word == 0
    assert loc.setoran_mode == "surat"
    assert loc.setoran_ke == 1
    assert loc.get_setoran_description() == "Surat 1"
    print(f"[PASS] Test 1: Surat 1 → {loc}")
    
    # Test 2: Juz mode
    loc = await helper.get_location("juz", 1)
    assert loc.surah == 1
    assert loc.setoran_mode == "juz"
    assert loc.setoran_ke == 1
    assert loc.get_setoran_description() == "Juz 1"
    print(f"[PASS] Test 2: Juz 1 → {loc}")
    
    # Test 3: Juz 30
    loc = await helper.get_location("juz", 30)
    assert loc.surah == 78  # An-Naba
    assert loc.setoran_mode == "juz"
    print(f"[PASS] Test 3: Juz 30 → {loc}")
    
    # Test 4: Validation
    is_valid, error = helper.validate_setoran("surat", 115)
    assert not is_valid
    assert "Invalid surah" in error
    print(f"[PASS] Test 4: Validation rejects invalid surah")
    
    # Test 5: Validation success
    is_valid, error = helper.validate_setoran("juz", 15)
    assert is_valid
    assert error is None
    print(f"[PASS] Test 5: Validation accepts valid juz")
    
    # Test 6: Get setoran info
    info = await helper.get_setoran_info("juz", 15)
    assert info is not None
    assert info["setoran_mode"] == "juz"
    assert info["ke"] == 15
    assert "surah_name" in info
    print(f"[PASS] Test 6: Get setoran info for Juz 15")
    print(f"         Description: {info['description']}")
    print(f"         Start: {info['start_location']}")
    
    print("\n[PASS] All Setoran helper tests passed!\n")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_setoran_helper())
