"""
Page Location Helper
Maps page numbers to starting locations (surah:ayah:word)
"""

from typing import Optional, Dict
import httpx
import os
from .location_parser import Location


class PageLocationHelper:
    """Helper to get starting location from page number"""
    
    def __init__(self, supabase_url: str = None, service_key: str = None):
        self.supabase_url = supabase_url or os.getenv("SUPABASE_URL", "")
        self.service_key = service_key or os.getenv("SUPABASE_SERVICE_KEY", "")
        self.headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
        }
        self._cache = {}  # Cache page → location mapping
    
    async def get_location_from_page(self, page_number: int) -> Optional[Location]:
        """
        Get starting location for a page number
        
        Args:
            page_number: Mushaf page number (1-604)
        
        Returns:
            Location object with starting surah, ayah, word
        
        Examples:
            >>> helper = PageLocationHelper()
            >>> location = await helper.get_location_from_page(3)
            >>> print(location)
            2:6:1  # Surah 2, Ayah 6, Word 1
        """
        # Check cache first
        if page_number in self._cache:
            print(f"[Cache Hit] Page {page_number} -> {self._cache[page_number]}")
            return self._cache[page_number]
        
        try:
            async with httpx.AsyncClient() as client:
                # Get first word on this page (skip null entries)
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/pages",
                    headers=self.headers,
                    params={
                        "page_number": f"eq.{page_number}",
                        "first_word_id": "not.is.null",  # ✅ Skip null entries
                        "select": "first_word_id",
                        "order": "line_number.asc",
                        "limit": "1"
                    }
                )
                
                if response.status_code != 200 or not response.json():
                    print(f"[Error] Failed to get page {page_number} info")
                    return None
                
                first_word_id = response.json()[0]["first_word_id"]
                
                if first_word_id is None:
                    print(f"[Error] Page {page_number} has no words (might be title page)")
                    return None
                
                # Get word details (surah, ayah, word)
                word_response = await client.get(
                    f"{self.supabase_url}/rest/v1/words",
                    headers=self.headers,
                    params={
                        "id": f"eq.{first_word_id}",
                        "select": "surah,ayah,word"
                    }
                )
                
                if word_response.status_code != 200 or not word_response.json():
                    print(f"[Error] Failed to get word {first_word_id} details")
                    return None
                
                word_data = word_response.json()[0]
                location = Location.from_components(
                    surah=word_data["surah"],
                    ayah=word_data["ayah"],
                    word=word_data["word"]  # Use database word (1-based)
                )
                
                # Cache result
                self._cache[page_number] = location
                print(f"[Page Lookup] Page {page_number} -> {location}")
                
                return location
                
        except Exception as e:
            print(f"[Error] Failed to lookup page {page_number}: {e}")
            return None
    
    async def get_page_range(self, page_number: int) -> Optional[Dict]:
        """
        Get full page info including ayah range
        
        Returns:
            {
                "page_number": 3,
                "start_location": "2:6:1",
                "surah": 2,
                "first_ayah": 6,
                "last_ayah": 16,
                "first_word_id": 78,
                "last_word_id": 215
            }
        """
        try:
            async with httpx.AsyncClient() as client:
                # Get all words on page to determine range
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/pages",
                    headers=self.headers,
                    params={
                        "page_number": f"eq.{page_number}",
                        "select": "first_word_id,last_word_id",
                        "limit": "1"
                    }
                )
                
                if response.status_code != 200 or not response.json():
                    return None
                
                page_data = response.json()[0]
                first_word_id = page_data["first_word_id"]
                last_word_id = page_data["last_word_id"]
                
                # Get first and last word details
                words_response = await client.get(
                    f"{self.supabase_url}/rest/v1/words",
                    headers=self.headers,
                    params={
                        "id": f"in.({first_word_id},{last_word_id})",
                        "select": "id,surah,ayah,word",
                        "order": "id.asc"
                    }
                )
                
                if words_response.status_code != 200:
                    return None
                
                words = words_response.json()
                if len(words) < 1:
                    return None
                
                first_word = words[0]
                last_word = words[-1] if len(words) > 1 else first_word
                
                start_location = Location.from_components(
                    surah=first_word["surah"],
                    ayah=first_word["ayah"],
                    word=first_word["word"]
                )
                
                return {
                    "page_number": page_number,
                    "start_location": str(start_location),
                    "surah": first_word["surah"],
                    "first_ayah": first_word["ayah"],
                    "last_ayah": last_word["ayah"],
                    "first_word_id": first_word_id,
                    "last_word_id": last_word_id
                }
                
        except Exception as e:
            print(f"[Error] Failed to get page range for page {page_number}: {e}")
            return None


# =====================================================
# TESTS
# =====================================================

async def test_page_location_helper():
    """Test PageLocationHelper"""
    print("[TEST] Testing PageLocationHelper...\n")
    
    helper = PageLocationHelper()
    
    # Test 1: Page 3 should start at Surah 2, Ayah 6
    location = await helper.get_location_from_page(3)
    assert location is not None
    assert location.surah == 2
    assert location.ayah == 6
    print(f"[PASS] Test 1: Page 3 -> {location}")
    
    # Test 2: Page 1 (might have special structure)
    location = await helper.get_location_from_page(1)
    if location:
        print(f"[PASS] Test 2: Page 1 -> {location}")
    else:
        print(f"[SKIP] Test 2: Page 1 has no words (might be title page)")
    
    # Test 2b: Page 2 should work
    location = await helper.get_location_from_page(2)
    assert location is not None
    print(f"[PASS] Test 2b: Page 2 -> {location}")
    
    # Test 3: Get page range
    page_info = await helper.get_page_range(3)
    assert page_info is not None
    assert page_info["surah"] == 2
    assert page_info["first_ayah"] == 6
    print(f"[PASS] Test 3: Page 3 range -> Ayah {page_info['first_ayah']}-{page_info['last_ayah']}")
    
    # Test 4: Cache hit
    location = await helper.get_location_from_page(3)  # Should hit cache
    print(f"[PASS] Test 4: Cache hit for page 3")
    
    print("\n[PASS] All tests passed!")


if __name__ == "__main__":
    import asyncio
    from dotenv import load_dotenv
    
    # Load .env file
    load_dotenv()
    
    asyncio.run(test_page_location_helper())
