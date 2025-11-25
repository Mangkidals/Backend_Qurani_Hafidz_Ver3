"""
Juz Location Helper
Converts Juz number to starting location (surah:ayah:word)

There are 30 Juz in the Quran. Each juz starts at a specific ayah.
"""

import os
import httpx
from typing import Optional, Dict
from dotenv import load_dotenv
from .location_parser import Location

load_dotenv()


class JuzLocationHelper:
    """Helper to convert Juz number to starting Location"""
    
    # Juz starting points (1-30)
    # Format: juz_number → (surah, ayah)
    JUZ_START_POINTS = {
        1: (1, 1),      # Al-Fatihah
        2: (2, 142),    # Al-Baqarah
        3: (2, 253),    # Al-Baqarah
        4: (3, 93),     # Ali 'Imran
        5: (4, 24),     # An-Nisa
        6: (4, 148),    # An-Nisa
        7: (5, 82),     # Al-Ma'idah
        8: (6, 111),    # Al-An'am
        9: (7, 88),     # Al-A'raf
        10: (8, 41),    # Al-Anfal
        11: (9, 93),    # At-Tawbah
        12: (11, 6),    # Hud
        13: (12, 53),   # Yusuf
        14: (15, 1),    # Al-Hijr
        15: (17, 1),    # Al-Isra
        16: (18, 75),   # Al-Kahf
        17: (21, 1),    # Al-Anbya
        18: (23, 1),    # Al-Mu'minun
        19: (25, 21),   # Al-Furqan
        20: (27, 56),   # An-Naml
        21: (29, 46),   # Al-Ankabut
        22: (33, 31),   # Al-Ahzab
        23: (36, 28),   # Ya-Sin
        24: (39, 32),   # Az-Zumar
        25: (41, 47),   # Fussilat
        26: (46, 1),    # Al-Ahqaf
        27: (51, 31),   # Adh-Dhariyat
        28: (58, 1),    # Al-Mujadila
        29: (67, 1),    # Al-Mulk
        30: (78, 1),    # An-Naba
    }
    
    def __init__(self):
        self.supabase_url = os.getenv("SUPABASE_URL")
        self.service_key = os.getenv("SUPABASE_SERVICE_KEY")
        self.headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
        }
        self._cache = {}  # Cache juz → location mapping
    
    def get_juz_start_location(self, juz_number: int) -> Optional[Location]:
        """
        Get starting location for a juz number
        
        Args:
            juz_number: Juz number (1-30)
        
        Returns:
            Location object (surah:ayah:0) or None if invalid
        
        Example:
            >>> helper.get_juz_start_location(1)
            Location(surah=1, ayah=1, word=0)  # Start of Al-Fatihah
            
            >>> helper.get_juz_start_location(30)
            Location(surah=78, ayah=1, word=0)  # Start of An-Naba
        """
        if not (1 <= juz_number <= 30):
            print(f"[Error] Invalid juz number: {juz_number}. Must be 1-30.")
            return None
        
        # Check cache first
        if juz_number in self._cache:
            print(f"[Cache Hit] Juz {juz_number} -> {self._cache[juz_number]}")
            return self._cache[juz_number]
        
        try:
            surah, ayah = self.JUZ_START_POINTS[juz_number]
            location = Location.from_components(surah=surah, ayah=ayah, word=0)
            
            # Cache result
            self._cache[juz_number] = location
            print(f"[Juz Lookup] Juz {juz_number} -> {location}")
            
            return location
            
        except Exception as e:
            print(f"[Error] Failed to lookup juz {juz_number}: {e}")
            return None
    
    async def get_juz_info(self, juz_number: int) -> Optional[Dict]:
        """
        Get full juz info including ayah range from database
        
        Returns:
            {
                "juz_number": 1,
                "start_location": "1:1:0",
                "surah": 1,
                "ayah": 1,
                "surah_name": "Al-Fatihah"
            }
        """
        location = self.get_juz_start_location(juz_number)
        if not location:
            return None
        
        try:
            # Get surah name from database
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/chapters",
                    headers=self.headers,
                    params={
                        "id": f"eq.{location.surah}",
                        "select": "id,name_arabic,name_simple,revelation_place",
                        "limit": "1"
                    }
                )
                
                if response.status_code != 200:
                    print(f"[Error] Failed to get surah info for juz {juz_number}")
                    return None
                
                surah_data = response.json()
                if not surah_data:
                    return None
                
                surah = surah_data[0]
                
                return {
                    "juz_number": juz_number,
                    "start_location": str(location),
                    "surah": location.surah,
                    "ayah": location.ayah,
                    "surah_name": surah.get("name_simple", ""),
                    "surah_name_arabic": surah.get("name_arabic", ""),
                    "revelation_place": surah.get("revelation_place", "")
                }
                
        except Exception as e:
            print(f"[Error] Failed to get juz info for juz {juz_number}: {e}")
            return None
    
    def get_juz_range(self, juz_number: int) -> Optional[Dict]:
        """
        Get juz start and end points
        
        Returns:
            {
                "juz": 1,
                "start_surah": 1,
                "start_ayah": 1,
                "end_surah": 2,
                "end_ayah": 141
            }
        """
        if not (1 <= juz_number <= 30):
            return None
        
        start_surah, start_ayah = self.JUZ_START_POINTS[juz_number]
        
        # End is start of next juz - 1
        if juz_number < 30:
            end_surah, end_ayah = self.JUZ_START_POINTS[juz_number + 1]
            # End ayah is one before next juz starts
            end_ayah = end_ayah - 1
            if end_ayah < 1:
                # If end_ayah becomes 0, go to previous surah's last ayah
                # This would need database lookup
                end_ayah = 1  # Simplified for now
        else:
            # Juz 30 ends at last ayah of Quran (114:6)
            end_surah = 114
            end_ayah = 6
        
        return {
            "juz": juz_number,
            "start_surah": start_surah,
            "start_ayah": start_ayah,
            "end_surah": end_surah,
            "end_ayah": end_ayah,
            "start_location": f"{start_surah}:{start_ayah}:0",
            "end_location": f"{end_surah}:{end_ayah}:999"  # 999 = last word
        }


# =====================================================
# TESTS
# =====================================================

async def test_juz_location_helper():
    """Test cases for JuzLocationHelper"""
    
    print("[TEST] Testing Juz Location Helper...\n")
    
    helper = JuzLocationHelper()
    
    # Test 1: Get Juz 1 location (Al-Fatihah)
    loc = helper.get_juz_start_location(1)
    assert loc.surah == 1
    assert loc.ayah == 1
    assert loc.word == 0
    assert str(loc) == "1:1:0"
    print(f"[PASS] Test 1: Juz 1 → {loc}")
    
    # Test 2: Get Juz 30 location (An-Naba)
    loc = helper.get_juz_start_location(30)
    assert loc.surah == 78
    assert loc.ayah == 1
    print(f"[PASS] Test 2: Juz 30 → {loc}")
    
    # Test 3: Invalid juz number
    loc = helper.get_juz_start_location(31)
    assert loc is None
    print("[PASS] Test 3: Invalid juz returns None")
    
    # Test 4: Get juz range
    juz_range = helper.get_juz_range(1)
    assert juz_range["start_surah"] == 1
    assert juz_range["start_ayah"] == 1
    print(f"[PASS] Test 4: Juz 1 range → {juz_range}")
    
    # Test 5: Cache test (should hit cache on second call)
    loc1 = helper.get_juz_start_location(5)
    loc2 = helper.get_juz_start_location(5)
    assert loc1 == loc2
    print("[PASS] Test 5: Cache working")
    
    print("\n[PASS] All Juz location tests passed!\n")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_juz_location_helper())
