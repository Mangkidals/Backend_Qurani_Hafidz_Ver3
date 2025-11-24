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
        user_id: str,
        surah_id: int,
        ayah: int,
        matched: float,
        errors: float,
        skipped: float,
        position: int = 0,
        verse_status: dict = None,
        word_status_map: dict = None,  # ✅ NEW: Per-word status colors
        tartib_status: dict = None,
        tartib_stats: dict = None,
        user_uuid: str = None,
        user_email: str = None,
        status: str = "completed",  # ✅ Support paused/stopped/completed
    ) -> Optional[dict]:
        """
        Save recitation session to Supabase live_sessions table
        
        Args:
            session_id: Unique session identifier
            user_id: User identifier (text, for backward compatibility)
            surah_id: Surah number
            ayah: Current ayah number
            matched: Percentage of matched words
            errors: Percentage of errors
            skipped: Percentage of skipped words
            position: Current word position (0-based index)
            verse_status: Dictionary mapping ayah numbers to permanent status
            word_status_map: Dictionary mapping {ayah: {word_index: status}} for word colors
            tartib_status: Dictionary mapping ayah numbers to tartib evaluation (correct/skipped/unread)
            tartib_stats: Statistics for tartib evaluation (correct, skipped, total counts)
            user_uuid: UUID from auth.users (for authenticated users)
            status: Session status (paused/stopped/completed)
        
        Returns:
            Response data or None if failed
        """
        if not self.enabled:
            print("Supabase not configured, skipping save")
            return None
        
        try:
            async with httpx.AsyncClient() as client:
                # ✅ FIX: Use email if available
                display_user_id = user_email or user_id or "anonymous"
                
                payload = {
                    "session_id": session_id,
                    "user_id": display_user_id,
                    "surah_id": surah_id,
                    "ayah": ayah,
                    "position": position,
                    "mode": "surah",
                    "data": {
                        "matched": matched,
                        "errors": errors,
                        "skipped": skipped,
                        "verse_status": verse_status or {},
                        "word_status_map": word_status_map or {},  # ✅ NEW: Save word colors
                        "tartib_status": tartib_status or {},
                        "tartib_stats": tartib_stats or {}
                    },
                    "status": status  # ✅ Support paused/stopped/completed
                }
                
                if user_uuid:
                    payload["user_uuid"] = user_uuid
                    print(f"💾 Saving session: {user_email} ({user_uuid})")
                else:
                    print(f"💾 Saving anonymous session")
                
                # ✅ UPSERT: Update if session_id exists, insert if not
                # Use DELETE + INSERT approach for guaranteed upsert
                # First, try to delete existing session with same session_id
                delete_response = await client.delete(
                    f"{self.supabase_url}/rest/v1/live_sessions?session_id=eq.{session_id}",
                    headers=self.headers
                )
                
                # Then insert the new/updated session
                response = await client.post(
                    f"{self.supabase_url}/rest/v1/live_sessions",
                    headers=self.headers,
                    json=payload
                )
                
                if response.status_code in [200, 201]:
                    try:
                        return response.json()
                    except Exception:
                        # Some Supabase configs return empty body on 201
                        return {"status": "ok", "code": response.status_code}
                else:
                    print(f"Failed to save session: {response.status_code} - {response.text}")
                    return None
        
        except Exception as e:
            print(f"Error saving to Supabase: {e}")
            return None
    
    async def save_transcript(
        self,
        session_id: str,
        transcript: str,
        is_final: bool = False,
        user_uuid: str = None
    ) -> Optional[dict]:
        """
        Save transcript to transcript_logs table
        """
        if not self.enabled:
            return None
        
        try:
            async with httpx.AsyncClient() as client:
                payload = {
                    "session_id": session_id,
                    "transcript": transcript,
                    "is_final": is_final
                }
                if user_uuid:
                    payload["user_uuid"] = user_uuid
                
                response = await client.post(
                    f"{self.supabase_url}/rest/v1/transcript_logs",
                    headers=self.headers,
                    json=payload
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
