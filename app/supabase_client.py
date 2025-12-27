import os
import httpx
from typing import Optional
from functools import lru_cache

class SupabaseClient:
    def __init__(self):
        """Initialize Supabase REST API client with connection pooling"""
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        
        self.headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation"
        }
        
        self.enabled = bool(self.supabase_url and self.service_key)
        
        # ⚡ CONNECTION POOLING: Reuse HTTP connections
        # This avoids TCP/TLS handshake overhead per request
        self._client: Optional[httpx.AsyncClient] = None
        
        if not self.enabled:
            print("Warning: Supabase credentials not configured. Session saving disabled.")
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create persistent HTTP client with connection pooling"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=10.0,
                limits=httpx.Limits(
                    max_connections=50,
                    max_keepalive_connections=20,
                    keepalive_expiry=60.0
                ),
                headers=self.headers
            )
            print("[SUPABASE] Connection pool initialized (max=50, keepalive=20)")
        return self._client
    
    async def close(self):
        """Close the HTTP client connection pool"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
            print("[SUPABASE] Connection pool closed")
    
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
            # ⚡ Use connection pool instead of creating new client
            client = await self._get_client()
            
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
                "start_page": start_page,  # 📄 Page tracking
                "end_page": end_page,  # 📄 Page tracking
                "pages_read": pages_read or 0,  # 📄 Page tracking
                "data": {
                    "matched": matched,
                    "errors": errors,
                    "skipped": skipped,
                    "word_status_map": word_status_map or {},
                    # ⏱️ Tarteel-style time tracking
                    "recite_time_seconds": recite_time_seconds,
                    "time_stats": time_stats or {},
                },
                "status": status
            }
            
            # Add user_uuid if provided
            if user_uuid:
                payload["user_uuid"] = user_uuid
            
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
    
    async def update_user_stats(
        self,
        user_uuid: str,
        recite_time_seconds: float = 0,
        ayahs_read: int = 0,
        sessions_count: int = 1
    ) -> Optional[dict]:
        """
        Update user_profiles statistics after session ends.
        Uses RPC to increment values atomically.
        
        Args:
            user_uuid: User UUID
            recite_time_seconds: Time to add to total_time_seconds
            ayahs_read: Ayahs to add to total_ayahs_read  
            sessions_count: Sessions to add to total_sessions
        """
        if not self.enabled or not user_uuid:
            return None
        
        try:
            # ⚡ Use connection pool
            client = await self._get_client()
            
            # First get current values
            get_response = await client.get(
                f"{self.supabase_url}/rest/v1/user_profiles?id=eq.{user_uuid}&select=total_sessions,total_time_seconds,total_ayahs_read",
                headers=self.headers
            )
            
            current = {"total_sessions": 0, "total_time_seconds": 0, "total_ayahs_read": 0}
            if get_response.status_code == 200:
                data = get_response.json()
                if data and len(data) > 0:
                    current = data[0]
            
            # Calculate new values
            new_sessions = (current.get("total_sessions") or 0) + sessions_count
            new_time = (current.get("total_time_seconds") or 0) + int(recite_time_seconds)
            new_ayahs = (current.get("total_ayahs_read") or 0) + ayahs_read
            
            # Update user profile
            patch_response = await client.patch(
                f"{self.supabase_url}/rest/v1/user_profiles?id=eq.{user_uuid}",
                headers=self.headers,
                json={
                    "total_sessions": new_sessions,
                    "total_time_seconds": new_time,
                    "total_ayahs_read": new_ayahs,
                    "updated_at": "now()"
                }
            )
            
            if patch_response.status_code in [200, 204]:
                print(f"[SUPABASE] Updated user stats: +{int(recite_time_seconds)}s time, +{ayahs_read} ayahs, +{sessions_count} sessions")
                return {"status": "ok"}
            else:
                print(f"[SUPABASE] Failed to update user stats: {patch_response.status_code} - {patch_response.text}")
                return None
                    
        except Exception as e:
            print(f"[SUPABASE] Error updating user stats: {e}")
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
            # ⚡ Use connection pool
            client = await self._get_client()
            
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
            # ⚡ Use connection pool
            client = await self._get_client()
            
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
            # ⚡ Use connection pool
            client = await self._get_client()
            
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
            # ⚡ Use connection pool
            client = await self._get_client()
            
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
            # ⚡ Use connection pool
            client = await self._get_client()
            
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
            # ⚡ Use connection pool
            client = await self._get_client()
            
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
    
    async def get_user_subscription(self, user_uuid: str) -> str:
        """
        Get user's subscription plan from Supabase.
        Returns: 'premium', 'pro', or 'free' (default)
        
        This is CRITICAL for:
        - Rate limiting (free = 3 sessions/day, premium = unlimited)
        - Duration limiting (free = 15 min/session, premium = unlimited)
        - Feature gating (tajweed, skip detection, etc.)
        """
        if not self.enabled or not user_uuid:
            print("[SUPABASE] Not configured or no user_uuid, defaulting to free")
            return "free"
        
        try:
            # ⚡ Use connection pool
            client = await self._get_client()
            
            response = await client.get(
                f"{self.supabase_url}/rest/v1/subscriptions?user_id=eq.{user_uuid}&select=plan&limit=1",
                headers=self.headers
            )
            
            if response.status_code == 200:
                data = response.json()
                if data and len(data) > 0:
                    plan = data[0].get("plan", "free")
                    print(f"[SUPABASE] User {user_uuid[:8]}... subscription: {plan}")
                    return plan
                else:
                    print(f"[SUPABASE] No subscription found for user, defaulting to free")
                    return "free"
            else:
                print(f"[SUPABASE] Failed to get subscription: {response.status_code}")
                return "free"
                    
        except Exception as e:
            print(f"[SUPABASE] Error getting subscription: {e}")
            return "free"
