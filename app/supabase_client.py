import os
import httpx
from typing import Optional

class SupabaseClient:
    def __init__(self):
        """Initialize Supabase REST API client"""
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        
        self.headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation"
        }
        
        self.enabled = bool(self.supabase_url and self.service_key)
        
        if not self.enabled:
            print("Warning: Supabase credentials not configured. Session saving disabled.")
    
    async def save_session(
        self,
        session_id: str,
        user_name: str,
        surah_id: int,
        ayah: int,
        matched: float,
        errors: float,
        skipped: float,
        position: int = 0,
        location: str = None,
        mode: str = "surah",
        page_number: int = None,
        juz_number: int = None,
        user_uuid: str = None,
        word_status_map: dict = None,
        status: str = "active",
        recite_time_seconds: float = None,  # ⏱️ NEW: Tarteel-style time tracking
        time_stats: dict = None,  # ⏱️ NEW: Detailed time statistics
        start_page: int = None,  # 📄 NEW: Page tracking - start page
        end_page: int = None,  # 📄 NEW: Page tracking - end page
        pages_read: int = None,  # 📄 NEW: Page tracking - pages read count
    ) -> Optional[dict]:
        """
        Save/update recitation session to Supabase live_sessions table using UPSERT
        
        Args:
            session_id: Unique session identifier
            user_name: User display name from user_profiles.full_name
            surah_id: Surah number (1-114)
            ayah: Current ayah number
            matched: Percentage of matched words
            errors: Percentage of errors
            skipped: Percentage of skipped words
            position: Current word position (0-indexed)
            location: Position in format "surah:ayah:word" (e.g., "36:1:5")
            mode: Recitation mode - "surah", "page", or "juz"
            page_number: Page number (1-604) for page mode
            juz_number: Juz number (1-30) for juz mode
            user_uuid: User UUID from auth
            word_status_map: Word-level status tracking
            status: Session status - "active", "paused", "completed"
        
        Returns:
            Response data or None if failed
        """
        if not self.enabled:
            print("[SUPABASE] Not configured, skipping save")
            return None
        
        # Build location if not provided
        if not location:
            location = f"{surah_id}:{ayah}:{position + 1}"
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Prepare payload
                payload = {
                    "session_id": session_id,
                    "user_name": user_name,
                    "surah_id": surah_id,
                    "ayah": ayah,
                    "position": position,
                    "location": location,
                    "mode": mode,
                    "page_number": page_number,
                    "juz_number": juz_number,
                    "start_page": start_page,  # 📄 NEW: Page tracking
                    "end_page": end_page,  # 📄 NEW: Page tracking
                    "pages_read": pages_read or 0,  # 📄 NEW: Page tracking
                    "data": {
                        "matched": matched,
                        "errors": errors,
                        "skipped": skipped,
                        "word_status_map": word_status_map or {},
                        # ⏱️ NEW: Tarteel-style time tracking
                        "recite_time_seconds": recite_time_seconds,
                        "time_stats": time_stats or {},
                    },
                    "status": status
                }
                
                # Add user_uuid if provided
                if user_uuid:
                    payload["user_uuid"] = user_uuid
                
                # DEBUG: Log integer fields to find "33.3" issue
                print(f"[DEBUG SAVE] Integer fields: surah_id={surah_id}({type(surah_id).__name__}), ayah={ayah}({type(ayah).__name__}), position={position}({type(position).__name__})")
                print(f"[DEBUG SAVE] Page fields: page_number={page_number}, start_page={start_page}, end_page={end_page}, pages_read={pages_read}")
                
                # Try UPSERT first (POST with on_conflict)
                upsert_url = f"{self.supabase_url}/rest/v1/live_sessions?on_conflict=session_id"
                headers = {**self.headers, "Prefer": "resolution=merge-duplicates"}
                
                response = await client.post(
                    upsert_url,
                    headers=headers,
                    json=payload
                )
                
                if response.status_code in [200, 201]:
                    print(f"[SUPABASE] Session {session_id} saved - location: {location}, mode: {mode}")
                    try:
                        return response.json()
                    except Exception:
                        return {"status": "ok", "code": response.status_code}
                elif response.status_code == 409:
                    # Conflict - try PATCH instead
                    print(f"[SUPABASE] Conflict detected, using PATCH for session {session_id}")
                    patch_url = f"{self.supabase_url}/rest/v1/live_sessions?session_id=eq.{session_id}"
                    patch_response = await client.patch(
                        patch_url,
                        headers=self.headers,
                        json=payload
                    )
                    if patch_response.status_code in [200, 204]:
                        print(f"[SUPABASE] Session {session_id} updated via PATCH - location: {location}")
                        return {"status": "ok", "code": patch_response.status_code}
                    else:
                        print(f"[SUPABASE] PATCH failed: {patch_response.status_code} - {patch_response.text}")
                        return None
                else:
                    print(f"[SUPABASE] Failed to save session: {response.status_code} - {response.text}")
                    return None
        
        except Exception as e:
            print(f"[SUPABASE] Error saving session: {e}")
            return None
    
    async def update_session_location(
        self,
        session_id: str,
        location: str,
        ayah: int,
        position: int,
        status: str = "active"
    ) -> Optional[dict]:
        """
        Update session location (lightweight update for real-time tracking)
        """
        if not self.enabled:
            return None
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.patch(
                    f"{self.supabase_url}/rest/v1/live_sessions?session_id=eq.{session_id}",
                    headers=self.headers,
                    json={
                        "location": location,
                        "ayah": ayah,
                        "position": position,
                        "status": status,
                        "updated_at": "now()"
                    }
                )
                
                if response.status_code in [200, 204]:
                    return {"status": "ok"}
                else:
                    print(f"[SUPABASE] Failed to update location: {response.status_code}")
                    return None
        except Exception as e:
            print(f"[SUPABASE] Error updating location: {e}")
            return None
    
    async def get_user_sessions(
        self,
        user_uuid: str,
        mode: str = None,
        limit: int = 10
    ) -> list:
        """
        Get user's recent sessions
        """
        if not self.enabled:
            return []
        
        try:
            async with httpx.AsyncClient() as client:
                url = f"{self.supabase_url}/rest/v1/live_sessions?user_uuid=eq.{user_uuid}&order=updated_at.desc&limit={limit}"
                if mode:
                    url += f"&mode=eq.{mode}"
                
                response = await client.get(url, headers=self.headers)
                
                if response.status_code == 200:
                    return response.json()
                return []
        except Exception as e:
            print(f"[SUPABASE] Error fetching sessions: {e}")
            return []
    
    async def get_user_profile(self, user_uuid: str) -> Optional[dict]:
        """
        Get user profile from user_profiles table
        Returns: {id, email, full_name, avatar_url} or None
        """
        if not self.enabled or not user_uuid:
            return None
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/user_profiles?id=eq.{user_uuid}&select=id,email,full_name,avatar_url",
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if data and len(data) > 0:
                        return data[0]
                return None
        except Exception as e:
            print(f"[SUPABASE] Error fetching user profile: {e}")
            return None
    
    async def save_transcript(
        self,
        session_id: str,
        transcript: str,
        is_final: bool = False
    ) -> Optional[dict]:
        """
        Save transcript to transcript_logs table
        """
        if not self.enabled:
            return None
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.supabase_url}/rest/v1/transcript_logs",
                    headers=self.headers,
                    json={
                        "session_id": session_id,
                        "transcript": transcript,
                        "is_final": is_final
                    }
                )
                
                if response.status_code in [200, 201]:
                    return response.json()
                else:
                    print(f"Failed to save transcript: {response.status_code}")
                    return None
        except Exception as e:
            print(f"Error saving transcript: {e}")
            return None
    
    async def get_sessions(self, limit: int = 10) -> list:
        """
        Retrieve recent sessions from Supabase
        """
        if not self.enabled:
            return []
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/sessions?order=created_at.desc&limit={limit}",
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"Failed to fetch sessions: {response.status_code}")
                    return []
        
        except Exception as e:
            print(f"Error fetching from Supabase: {e}")
            return []
    
    async def get_session(self, session_id: str) -> dict:
        """
        Get single session by session_id from Supabase
        """
        if not self.enabled:
            return None
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/sessions?session_id=eq.{session_id}&limit=1",
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return data[0] if data else None
                else:
                    print(f"Failed to fetch session: {response.status_code}")
                    return None
        
        except Exception as e:
            print(f"Error fetching session from Supabase: {e}")
            return None
