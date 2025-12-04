# app/page_tracker.py
"""
Page Tracker - Track which mushaf pages user has read
"""

import os
import httpx
from typing import Optional, Dict, Any, Tuple
from dotenv import load_dotenv

load_dotenv()


class PageTracker:
    """Track pages read during recitation session"""
    
    def __init__(self):
        self.supabase_url = os.getenv("SUPABASE_URL")
        self.supabase_key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_KEY")
        self.headers = {
            "apikey": self.supabase_key,
            "Authorization": f"Bearer {self.supabase_key}",
            "Content-Type": "application/json"
        }
        # Local cache for ayah->page mapping
        self._page_cache: Dict[str, int] = {}
        self._cache_loaded = False
    
    async def load_cache(self):
        """Load ayah_pages mapping into memory for fast lookup"""
        if self._cache_loaded:
            return
        
        if not self.supabase_url or not self.supabase_key:
            print("⚠️ PageTracker: Supabase not configured, skipping cache load")
            return
        
        try:
            async with httpx.AsyncClient() as client:
                # Supabase default limit is 1000, we have 6236 rows
                # Use Range header for pagination or increase limit
                headers = {
                    **self.headers,
                    "Range": "0-9999"  # Get all rows (we have 6236)
                }
                
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/ayah_pages?select=surah,ayah,page&order=surah,ayah",
                    headers=headers,
                    timeout=60.0
                )
                
                if response.status_code in [200, 206]:  # 206 = Partial Content (with Range)
                    data = response.json()
                    for row in data:
                        key = f"{row['surah']}:{row['ayah']}"
                        self._page_cache[key] = row['page']
                    self._cache_loaded = True
                    print(f"✅ PageTracker: Loaded {len(self._page_cache)} ayah->page mappings")
                else:
                    print(f"❌ PageTracker: Failed to load cache: {response.status_code} - {response.text[:200]}")
        except Exception as e:
            print(f"❌ PageTracker: Error loading cache: {e}")
    
    def get_page(self, surah: int, ayah: int) -> Optional[int]:
        """Get page number for a specific ayah"""
        key = f"{surah}:{ayah}"
        return self._page_cache.get(key)
    
    def get_page_from_location(self, location: str) -> Optional[int]:
        """Get page from location string (surah:ayah:word)"""
        try:
            parts = location.split(":")
            if len(parts) >= 2:
                surah = int(parts[0])
                ayah = int(parts[1])
                return self.get_page(surah, ayah)
        except:
            pass
        return None
    
    def calculate_pages_read(self, start_page: int, end_page: int) -> int:
        """Calculate number of pages read"""
        if start_page and end_page:
            return max(0, end_page - start_page + 1)
        return 0


class SessionPageTracker:
    """Track pages for a specific session"""
    
    def __init__(self, session_id: str, page_tracker: PageTracker):
        self.session_id = session_id
        self.page_tracker = page_tracker
        self.start_page: Optional[int] = None
        self.end_page: Optional[int] = None
        self.current_page: Optional[int] = None
        self.pages_visited: set = set()
    
    def on_location_change(self, surah: int, ayah: int):
        """Called when user moves to a new ayah"""
        page = self.page_tracker.get_page(surah, ayah)
        if page:
            # Set start page on first location
            if self.start_page is None:
                self.start_page = page
            
            # Always update end page to current
            self.end_page = page
            self.current_page = page
            self.pages_visited.add(page)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get page tracking stats"""
        pages_read = 0
        if self.start_page and self.end_page:
            pages_read = self.end_page - self.start_page + 1
        
        return {
            "start_page": self.start_page,
            "end_page": self.end_page,
            "current_page": self.current_page,
            "pages_read": pages_read,
            "unique_pages_visited": len(self.pages_visited)
        }


# Global instance
page_tracker = PageTracker()
