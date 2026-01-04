# app/routers/recite_router.py
"""
Main Recitation WebSocket Router
Handles /ws/recite endpoint for real-time Quran recitation processing

This is the core recitation handler with:
- Word-by-word processing
- Tarteel-style time tracking
- Audio quality analysis (optional)
- Session management
"""

import asyncio
import base64
import json
import time
import gc
from typing import Dict
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState
import numpy as np
import torch

from ..services.time_tracker import TarteelStyleTimeTracker, tarteel_time_trackers
from ..services.recitation_service import (
    get_recitation_status,
    recitation_to_word_status_map,
    word_status_map_to_recitation,
    calculate_stats_from_recitation,
)
from ..services.session_service import (
    save_session_metadata,
    get_session_metadata,
    update_word_status,
    update_session_location,
)
from ..services.constants import SESSION_TTL

router = APIRouter(tags=["Recitation"])

# GPU Memory cleanup counter
_inference_count = 0
_CLEANUP_INTERVAL = 15  # ⚡ OPTIMIZED: Clear GPU cache every 15 inferences (was 5 - too frequent)


def get_highest_position_from_recitation(session_id: str) -> tuple:
    """Get highest ayah and word position from recitation data"""
    recitation_data = get_recitation_status(session_id)
    if not recitation_data:
        return (1, 1)
    
    highest_ayah = 1
    highest_word = 1
    
    for location, status in recitation_data.items():
        if status > 0:  # Only count recited words
            parts = location.split(":")
            if len(parts) >= 3:
                ayah = int(parts[1])
                word = int(parts[2])
                if ayah > highest_ayah or (ayah == highest_ayah and word > highest_word):
                    highest_ayah = ayah
                    highest_word = word
    
    return (highest_ayah, highest_word)


class ReciteWebSocketHandler:
    """
    Handler class for /ws/recite WebSocket endpoint
    Encapsulates all state and processing logic
    """
    
    def __init__(
        self,
        websocket: WebSocket,
        whisper_service,
        text_aligner,
        vad_service,
        supabase_client,
        word_processor_class,
        page_tracker,
        redis_client,
        audio_quality_analyzer=None,
        audio_enhancer=None,
        tajweed_analyzer=None,
        duration_tracker_factory=None,
    ):
        self.websocket = websocket
        self.whisper_service = whisper_service
        self.text_aligner = text_aligner
        self.vad_service = vad_service
        self.supabase_client = supabase_client
        self.WordProcessorClass = word_processor_class
        self.page_tracker = page_tracker
        self.redis_client = redis_client
        self.audio_quality_analyzer = audio_quality_analyzer
        self.audio_enhancer = audio_enhancer
        self.tajweed_analyzer = tajweed_analyzer
        self.get_or_create_tracker = duration_tracker_factory
        
        # Session state
        self.session = self._init_session()
        self.word_processor = None
        self.sample_rate = 16000
        # 🔧 INCREASED: Longer chunks for better Arabic word capture
        self.chunk_duration = 1.5  # Was 0.5 - longer for complete words
        self.required_samples = int(self.sample_rate * self.chunk_duration)

    
    def _init_session(self) -> dict:
        """Initialize default session state"""
        return {
            "surah": 36,
            "current_ayah": 1,
            "audio_buffer": [],
            "verses": [],
            "last_alignment": [],
            "expected_ayah": 1,
            "session_id": f"{int(time.time())}",
            "user_id": "anonymous",
            "window_size": 2,
            "min_confidence": 0.55,
            "confirmation_buffer": {},
            "confirmation_threshold": 1,
            "tie_margin": 0.05,
            "processing_delay": 0.0,
            "stuck_count": 0,
            "stuck_threshold": 2,
            "pending_queue": [],
            "pending_cooldown": {},
            "silence_since": None,
            "hold_duration": 1.0,
            "buffer_duration": 0.0,
            "enable_audio_enhancement": True,
        }
    
    async def _safe_send(self, data: dict, max_retries: int = 3) -> bool:
        """
        🔧 ROBUST SEND: Send JSON with retry logic to prevent aggressive disconnects.
        
        Args:
            data: JSON data to send
            max_retries: Number of retry attempts (default 3)
        
        Returns:
            True if send succeeded, False otherwise
        """
        for attempt in range(max_retries):
            try:
                # Check WebSocket state before sending
                if self.websocket.client_state != WebSocketState.CONNECTED:
                    print(f"[WS] WebSocket not connected (state: {self.websocket.client_state})")
                    return False
                
                await self.websocket.send_json(data)
                return True
                
            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"[WS] Send attempt {attempt + 1} failed: {e}, retrying...")
                    await asyncio.sleep(0.1)  # 100ms retry delay
                else:
                    print(f"[WS] Send failed after {max_retries} attempts: {e}")
                    return False
        return False
    
    async def handle(self):
        """Main WebSocket handler loop"""
        await self.websocket.accept()
        self._is_connected = True
        self._last_ping = time.time()
        
        try:
            while self._is_connected:
                try:
                    # Use timeout to detect stale connections
                    raw = await asyncio.wait_for(
                        self.websocket.receive_text(),
                        timeout=30.0  # 🔧 INCREASED from 10s to prevent disconnect during ayah transitions
                    )
                except asyncio.TimeoutError:
                    # Send ping to keep connection alive
                    try:
                        await self.websocket.send_json({"type": "ping", "t": time.time()})
                        self._last_ping = time.time()
                        continue
                    except:
                        self._is_connected = False
                        break
                except Exception:
                    self._is_connected = False
                    break
                
                message = json.loads(raw)
                mtype = message.get("type")
                
                if mtype == "start":
                    await self._handle_start(message)
                elif mtype == "audio":
                    await self._handle_audio(message)
                elif mtype == "stop":
                    await self._handle_stop(message)
                    break
                elif mtype == "pause":
                    await self._handle_pause(message)
                elif mtype == "resume":
                    await self._handle_resume(message)
                elif mtype == "continue":
                    await self._handle_continue(message)
                elif mtype == "heartbeat":
                    try:
                        await self.websocket.send_json({
                            "type": "heartbeat_ack",
                            "timestamp": time.time()
                        })
                    except:
                        self._is_connected = False
                        break
                else:
                    try:
                        await self.websocket.send_json({
                            "type": "error",
                            "message": f"Unknown message type: {mtype}"
                        })
                    except:
                        self._is_connected = False
                        break
        
        except WebSocketDisconnect:
            self._is_connected = False
        except Exception as e:
            import traceback
            print(f"/ws/recite error: {e}")
            print(f"Traceback: {traceback.format_exc()}")
            self._is_connected = False
        finally:
            # Always try to save session on exit
            try:
                await self._handle_disconnect()
            except Exception as e:
                print(f"[WARN] Error in disconnect handler: {e}")
    
    async def _handle_start(self, message: dict):
        """Handle session start message"""
        # Use session_id from message if provided (for resume)
        if message.get("session_id"):
            self.session["session_id"] = message.get("session_id")
            print(f"[RESUME] Using existing session_id: {self.session['session_id']}")
        else:
            print(f"[NEW] Using generated session_id: {self.session['session_id']}")
        
        self.session["surah"] = int(message.get("surah", 36))
        self.session["current_ayah"] = int(message.get("ayah", 1))
        self.session["current_word"] = int(message.get("word", 1))
        self.session["audio_buffer"] = []
        self.session["verses"] = await self.text_aligner.get_surah_verses(self.session["surah"]) or []
        
        # Mode and location
        self.session["mode"] = message.get("mode", "surah")
        self.session["page_number"] = int(message.get("page_number")) if message.get("page_number") else None
        self.session["juz_number"] = int(message.get("juz_number")) if message.get("juz_number") else None
        self.session["location"] = f"{self.session['surah']}:{self.session['current_ayah']}:{self.session['current_word']}"
        
        # User info
        self.session["user_uuid"] = message.get("user_uuid")
        self.session["user_email"] = message.get("user_email", "")
        self.session["user_name"] = message.get("user_name") or message.get("user_email", "").split("@")[0] or "anonymous"
        self.session["user_id"] = self.session["user_name"]
        
        # Get ayah_words from Flutter
        self.session["ayah_words"] = message.get("ayah_words", {})
        if self.session["ayah_words"]:
            self.session["ayah_words"] = {int(k): v for k, v in self.session["ayah_words"].items()}
            print(f"[OPTIMIZED] Received {len(self.session['ayah_words'])} ayahs from Flutter")
        
        # Check for resume
        is_resume = message.get("is_resume", False)
        existing_session = get_session_metadata(self.session["session_id"])
        existing_surah = int(existing_session.get("surah", 0)) if existing_session else 0
        
        if is_resume and existing_session and existing_surah == self.session["surah"]:
            await self._restore_session(existing_session)
        else:
            if existing_session and existing_surah != self.session["surah"]:
                print(f"[INFO] Surah changed from {existing_surah} to {self.session['surah']} - starting fresh")
            print(f"[NEW] Session {self.session['session_id']} created fresh for surah {self.session['surah']}")
        
        # Save session metadata
        save_session_metadata(self.session["session_id"], {
            "surah": self.session["surah"],
            "location": self.session["location"],
            "mode": self.session["mode"],
            "user_uuid": self.session["user_uuid"],
            "user_name": self.session["user_name"],
            "status": "active",
            "created_at": existing_session.get("created_at", time.time()) if existing_session else time.time(),
        })
        
        # Initialize word processor
        self.word_processor = self.WordProcessorClass(self.text_aligner)
        
        # 🔧 FIX: If Flutter didn't send ayah_words, extract from pre-loaded verses
        # This prevents slow per-ayah database calls during recitation
        if self.session.get("ayah_words"):
            self.word_processor.set_ayah_words_from_flutter(self.session["ayah_words"])
        elif self.session.get("verses"):
            # Extract words from verses loaded at start
            extracted_words = {}
            for verse in self.session["verses"]:
                ayah_num = verse.get("number", 1)
                words = verse.get("words", [])
                if words:
                    extracted_words[ayah_num] = words
            if extracted_words:
                self.word_processor.set_ayah_words_from_flutter(extracted_words)
                print(f"[PRELOAD] Extracted {len(extracted_words)} ayahs from pre-loaded verses")
        
        start_ayah = self.session["current_ayah"]
        start_word = self.session["current_word"] - 1
        await self.word_processor.load_ayah_words(self.session["surah"], start_ayah)
        
        if start_word > 0:
            self.word_processor.current_word_index = start_word
        
        # Initialize Redis -q and -r
        await self._init_redis_keys(is_resume)
        
        # Initialize state
        self._init_session_state(message)
        
        # Initialize trackers
        tarteel_time_trackers[self.session["session_id"]] = TarteelStyleTimeTracker(self.session["session_id"])
        
        from ..page_tracker import SessionPageTracker
        self.session["page_tracker"] = SessionPageTracker(self.session["session_id"], self.page_tracker)
        self.session["page_tracker"].on_location_change(self.session["surah"], self.session["current_ayah"])
        
        # ✅ FIX: Fetch user's ACTUAL subscription plan from Supabase
        user_plan = "free"  # Default fallback
        user_uuid = self.session.get("user_uuid")
        
        if user_uuid:
            # First check Redis cache
            if self.redis_client and self.redis_client.is_available():
                cached_plan = self.redis_client.get_user_plan(user_uuid)
                if cached_plan.get("plan") != "free" or cached_plan.get("cached_at"):
                    user_plan = cached_plan.get("plan", "free")
                    print(f"[PLAN] Using cached plan: {user_plan}")
                else:
                    # Cache miss - fetch from Supabase
                    user_plan = await self.supabase_client.get_user_subscription(user_uuid)
                    # Cache the result for 5 minutes
                    self.redis_client.cache_user_plan(user_uuid, user_plan, ttl=300)
                    print(f"[PLAN] Fetched from Supabase and cached: {user_plan}")
            else:
                # No Redis - fetch directly from Supabase
                user_plan = await self.supabase_client.get_user_subscription(user_uuid)
                print(f"[PLAN] Fetched from Supabase (no cache): {user_plan}")
        else:
            print(f"[PLAN] No user_uuid, defaulting to free")
        
        self.session["user_plan"] = user_plan
        
        if self.get_or_create_tracker:
            self.session["duration_tracker"] = self.get_or_create_tracker(self.session["session_id"], user_plan)
        
        print(f"🚀 Session {self.session['session_id']}: Surah {self.session['surah']}, Ayah {self.session['current_ayah']} [Plan: {user_plan}]")
        
        # Build response
        wsm = recitation_to_word_status_map(self.session["session_id"])
        stats = calculate_stats_from_recitation(self.session["session_id"])
        
        await self.websocket.send_json({
            "type": "started",
            "session_id": self.session["session_id"],
            "surah": self.session["surah"],
            "ayah": self.session["current_ayah"],
            "word": self.session["current_word"],
            "location": self.session["location"],
            "mode": self.session["mode"],
            "word_status_map": wsm,
            "stats": stats,
            "user_plan": user_plan,  # ✅ NEW: Send plan to Flutter
            "message": "Recording started. Send audio chunks as base64 via type=audio",
            "expected_ayah": self.session["current_ayah"],
        })
    
    async def _restore_session(self, existing_session: dict):
        """Restore session from Redis/Supabase"""
        recitation_data = get_recitation_status(self.session["session_id"])
        
        if not recitation_data:
            print(f"[RESTORE] -r not in Redis, trying Supabase...")
            try:
                supabase_session = await self.supabase_client.get_session(self.session["session_id"])
                if supabase_session and supabase_session.get("word_status_map"):
                    wsm = supabase_session.get("word_status_map")
                    if isinstance(wsm, str):
                        wsm = json.loads(wsm)
                    word_status_map_to_recitation(self.session["session_id"], self.session["surah"], wsm)
                    recitation_data = get_recitation_status(self.session["session_id"])
                    print(f"[RESTORE] Loaded word_status_map from Supabase")
                    
                    if supabase_session.get("location"):
                        self.session["location"] = supabase_session.get("location")
            except Exception as e:
                print(f"[WARN] Failed to restore from Supabase: {e}")
        
        # Parse location
        location = existing_session.get("location", self.session["location"])
        self.session["location"] = location
        
        loc_parts = location.split(":")
        if len(loc_parts) >= 3:
            self.session["current_ayah"] = int(loc_parts[1])
            self.session["current_word"] = int(loc_parts[2])
        
        recited_count = sum(1 for v in recitation_data.values() if v > 0) if recitation_data else 0
        print(f"[RESTORE] Session {self.session['session_id']} restored: {recited_count} words recited")
    
    async def _init_redis_keys(self, is_resume: bool):
        """Initialize Redis -q and -r keys"""
        if not self.redis_client.is_available():
            return
        
        key_r = f"{self.session['session_id']}-r"
        existing_r = self.redis_client.client.exists(key_r)
        
        should_reset = False
        if existing_r:
            try:
                old_data = json.loads(self.redis_client.client.get(key_r))
                if old_data:
                    first_key = list(old_data.keys())[0]
                    old_surah = int(first_key.split(':')[0])
                    if old_surah != self.session["surah"]:
                        print(f"[REDIS] Surah changed {old_surah} → {self.session['surah']}, resetting -r")
                        should_reset = True
            except:
                should_reset = True
        
        if is_resume and existing_r and not should_reset:
            print(f"[REDIS] Resume mode - keeping existing -r data")
            return
        
        # Initialize new keys
        quran_data = {}
        recitation_data = {}
        
        if self.session.get("ayah_words"):
            for ayah_num, words in self.session["ayah_words"].items():
                for word_idx, word_text in enumerate(words):
                    location = f"{self.session['surah']}:{ayah_num}:{word_idx + 1}"
                    quran_data[location] = {"text": word_text}
                    recitation_data[location] = 0
            print(f"[REDIS] Using Flutter data: {len(self.session['ayah_words'])} ayahs")
        
        if not quran_data:
            verses = await self.text_aligner.get_surah_verses(self.session["surah"])
            if verses:
                for verse in verses:
                    ayah_num = verse.get("number", 1)
                    words = verse.get("words", [])
                    for word_idx, word_text in enumerate(words):
                        location = f"{self.session['surah']}:{ayah_num}:{word_idx + 1}"
                        quran_data[location] = {"text": word_text}
                        recitation_data[location] = 0
                print(f"[REDIS] Using Supabase data: {len(verses)} ayahs")
        
        if quran_data:
            key_q = f"{self.session['session_id']}-q"
            self.redis_client.client.set(key_q, json.dumps(quran_data, ensure_ascii=False), ex=SESSION_TTL)
            self.redis_client.client.set(key_r, json.dumps(recitation_data, ensure_ascii=False), ex=SESSION_TTL)
            print(f"[REDIS] Initialized {len(quran_data)} words")
    
    def _init_session_state(self, message: dict):
        """Initialize session state from message config"""
        self.session["tartib_status"] = {}
        self.session["expected_ayah"] = self.session["current_ayah"]
        self.session["verse_status"] = {}
        self.session["confirmation_buffer"] = {}
        self.session["miss_streak"] = 0
        self.session["silence_streak"] = 0
        self.session["rejection_log"] = []
        self.session["pending_queue"] = []
        self.session["pending_cooldown"] = {}
        self.session["silence_since"] = None
        
        # Config from client
        self.session["window_size"] = int(message.get("window_size", 2))
        self.session["min_confidence"] = float(message.get("min_confidence", 0.55))
        self.session["confirmation_threshold"] = int(message.get("confirmation_threshold", 1))
        self.session["processing_delay"] = float(message.get("processing_delay", 0.0))
        self.session["queue_min_duration"] = float(message.get("queue_min_duration", 1.0))  # 🔧 INCREASED from 0.3
        self.session["max_buffer_duration"] = float(message.get("max_buffer_duration", 3.0))  # 🔧 INCREASED from 2.0
        self.session["max_chunk_duration"] = float(message.get("max_chunk_duration", 2.5))  # 🔧 INCREASED from 1.5

        self.session["hold_duration"] = float(message.get("hold_duration", 1.0))
        self.session["enable_audio_enhancement"] = bool(message.get("enable_audio_enhancement", True))
    
    async def _handle_audio(self, message: dict):
        """Handle incoming audio data"""
        b64 = message.get("data")
        if not b64:
            return
        
        audio_bytes = base64.b64decode(b64)
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
        audio_float = (audio_array.astype(np.float32) / 32768.0).tolist()
        self.session["audio_buffer"].extend(audio_float)
        
        # 🔧 DEBUG: Log buffer size every 50 chunks
        if len(self.session["audio_buffer"]) % 8000 == 0:  # Every 0.5s at 16kHz
            print(f"[AUDIO DEBUG] Buffer: {len(self.session['audio_buffer'])/self.sample_rate:.2f}s")
        
        max_buffer_samples = int(self.sample_rate * self.session.get("max_buffer_duration", 10.0))  # 🔧 FIX: Match 4-8s config
        if len(self.session["audio_buffer"]) > max_buffer_samples:
            self.session["audio_buffer"] = self.session["audio_buffer"][-max_buffer_samples:]
        
        self.session["buffer_duration"] = len(self.session["audio_buffer"]) / self.sample_rate
        
        await self._process_buffer()
    async def _process_buffer(self):
        """Process audio buffer and emit progress"""
        global _inference_count
        
        # Check connection
        if not getattr(self, '_is_connected', True):
            return
        buffer_samples = len(self.session["audio_buffer"])
        if buffer_samples == 0:
            return
        
        buffer_duration = buffer_samples / self.sample_rate
        
        # 🔧 BALANCED: 2-4 seconds buffer
        # Less = faster response, More = better accuracy
        if buffer_duration < 2.0:  # Wait for 2s minimum
            return
        
        # Cap buffer at 4s to prevent memory issues
        max_buffer = 4.0
        if buffer_duration > max_buffer:
            excess = int((buffer_duration - max_buffer) * self.sample_rate)
            self.session["audio_buffer"] = self.session["audio_buffer"][excess:]
            buffer_samples = len(self.session["audio_buffer"])
        
        # Take audio chunk - 3s for processing
        slice_end = min(buffer_samples, int(3.0 * self.sample_rate))
        audio_chunk = np.array(self.session["audio_buffer"][:slice_end], dtype=np.float32)
        
        # 🎤 SILERO VAD - Primary speech detection (more accurate than RMS)
        # Only process when neural network detects actual speech
        vad_result = self.vad_service.detect_speech_detailed(audio_chunk, self.sample_rate)
        
        # 🚀 OPTIMIZED: Only log VAD when speech detected (reduce log spam)
        if vad_result['is_speech']:
            print(f"[VAD] SPEECH confidence={vad_result.get('confidence', 0):.2f} energy={vad_result.get('energy_level', 0):.4f}")
        
        # ⏱️ TIME TRACKING: Update time tracker with VAD result
        if self.session.get("session_id") in tarteel_time_trackers:
            tracker = tarteel_time_trackers[self.session["session_id"]]
            chunk_duration = slice_end / self.sample_rate  # Duration in seconds
            tracker.on_audio_chunk(vad_result['is_speech'], chunk_duration)
        
        if not vad_result['is_speech']:
            # No speech detected by Silero - skip Whisper processing
            self._consume_buffer(slice_end // 2)
            return
        
        # 🔧 NOISE SUPPRESSION - Filter background static and low-energy noise
        # Background noise typically at 0.04-0.06, real speech at 0.08+
        energy = vad_result.get('energy_level', 0)
        confidence = vad_result.get('confidence', 0)
        
        # Require BOTH high energy AND high VAD confidence
        if energy < 0.07:
            print(f"[SKIP] Noise floor ({energy:.4f}) - not real speech")
            self._consume_buffer(slice_end // 2)
            return
        
        if confidence < 0.80:
            print(f"[SKIP] Low VAD confidence ({confidence:.2f}) - uncertain speech")
            self._consume_buffer(slice_end // 2)
            return
        
        # Transcription
        t_start = time.time()
        try:
            # 🎯 GUIDED TRANSCRIPTION: Get upcoming expected words for better accuracy
            expected_words = None
            if self.word_processor:
                expected_words = self.word_processor.get_upcoming_words(count=3)
                if expected_words:
                    print(f"[GUIDED] Expected words: {expected_words}")
            
            # Use guided transcription if we have expected words
            if expected_words and len(expected_words) > 0:
                result = self.whisper_service.transcribe_guided(
                    audio_chunk, 
                    expected_words=expected_words,
                    language="ar", 
                    return_diagnostics=True
                )
            else:
                result = self.whisper_service.transcribe(audio_chunk, language="ar", return_diagnostics=True)
        except Exception as whisper_err:
            print(f"[WHISPER ERROR] {whisper_err}")
            self._consume_buffer(slice_end)
            return
        whisper_ms = (time.time() - t_start) * 1000
        
        # Yield control immediately after heavy processing
        await asyncio.sleep(0)
        
        # GPU Memory Management
        _inference_count += 1
        if _inference_count >= _CLEANUP_INTERVAL:
            _inference_count = 0
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        
        if isinstance(result, dict):
            transcription = result.get("text")
        else:
            transcription = result
        
        if not transcription:
            self.session["miss_streak"] = self.session.get("miss_streak", 0) + 1
            self._consume_buffer(slice_end // 2)
            return
        
        self.session["miss_streak"] = 0
        
        # 🔧 HALLUCINATION DETECTION: Skip repeated transcriptions
        # If Whisper outputs the same text 3+ times in a row, it's likely hallucinating
        last_transcripts = self.session.get("last_transcripts", [])
        last_transcripts.append(transcription)
        if len(last_transcripts) > 5:
            last_transcripts = last_transcripts[-5:]
        self.session["last_transcripts"] = last_transcripts
        
        # Count how many times the same transcription appeared consecutively
        repeat_count = 0
        for t in reversed(last_transcripts):
            if t == transcription:
                repeat_count += 1
            else:
                break
        
        if repeat_count >= 3:
            print(f"[HALLUCINATION] Skipping repeated transcript: '{transcription}' (x{repeat_count})")
            self._consume_buffer(slice_end)
            return
        
        # 🔧 PATTERN DETECTION: Check for hallucination patterns
        # Common hallucination: starts with "وَالْ" or similar prefixes repeated
        hallucination_patterns = ["وَالْمُؤْت", "وَالْمُؤْ", "وَالْمُ"]
        pattern_match_count = 0
        for t in last_transcripts[-4:]:
            for pattern in hallucination_patterns:
                if t.startswith(pattern):
                    pattern_match_count += 1
                    break
        
        if pattern_match_count >= 3:
            print(f"[HALLUCINATION PATTERN] Skipping similar transcripts (pattern detected)")
            self._consume_buffer(slice_end)
            return
        
        total_ms = (time.time() - t_start) * 1000
        print(f"🎤 '{transcription}' [Whisper:{whisper_ms:.0f}ms Total:{total_ms:.0f}ms]")
        
        # ⚡ REMOVED: 700ms artificial delay (was killing UX)
        # Results now appear immediately after processing
        
        # Word-by-word processing
        if self.word_processor:
            word_results = self.word_processor.process_transcript_words(transcription)
            
            for word_result in word_results:
                word_status = word_result["status"]
                word_ayah = word_result["ayah"]
                word_idx = word_result["word_index"]
                similarity = word_result.get("similarity", 0.0)
                
                # Save to Redis
                update_word_status(
                    self.session["session_id"],
                    self.session["surah"],
                    word_ayah,
                    word_idx,
                    word_status
                )
                
                self.session["current_word"] = word_idx + 1
                self.session["current_ayah"] = word_ayah
                
                # Update location
                update_session_location(
                    self.session["session_id"],
                    self.session["surah"],
                    word_ayah,
                    word_idx + 1,
                    position=word_idx
                )
                
                self.session["location"] = f"{self.session['surah']}:{word_ayah}:{word_idx + 1}"
                
                # 🔧 FIX: Check connection state and stop if disconnected
                if not getattr(self, '_is_connected', True):
                    print("[WS] Connection lost, stopping word processing")
                    return
                
                success = await self._safe_send({
                    "type": "word_feedback",
                    "surah": self.session["surah"],
                    "ayah": word_ayah,
                    "word_index": word_idx,
                    "expected_word": word_result["expected_word"],
                    "transcribed_word": word_result["transcribed_word"],
                    "status": word_status,
                    "similarity": word_result["similarity"],
                    "total_words": word_result["total_words"],
                    "is_complete": word_result["is_complete"],
                    "next_word_index": self.word_processor.current_word_index if self.word_processor else word_idx + 1
                })
                if not success:
                    self._is_connected = False
                    return
            
            # Check ayah completion
            if word_results and word_results[-1]["is_complete"]:
                completed_ayah = self.word_processor.current_ayah
                next_ayah = completed_ayah + 1
                total_ayahs = len(self.session.get("verses", []))
                
                # Check if next ayah exists before loading
                if total_ayahs > 0 and next_ayah > total_ayahs:
                    # Surah is complete!
                    print(f"✅ Surah {self.session['surah']} completed! (Ayah {completed_ayah}/{total_ayahs})")
                    
                    success = await self._safe_send({
                        "type": "surah_complete",
                        "surah": self.session["surah"],
                        "total_ayahs": total_ayahs,
                        "ayah": completed_ayah,
                        "message": f"Surah {self.session['surah']} completed!"
                    })
                    if not success:
                        self._is_connected = False
                        return
                else:
                    # Load next ayah
                    await self.word_processor.load_ayah_words(self.session["surah"], next_ayah)
                    
                    self.session["location"] = f"{self.session['surah']}:{next_ayah}:1"
                    self.session["current_ayah"] = next_ayah
                    self.session["current_word"] = 1
                    
                    success = await self._safe_send({
                        "type": "ayah_complete",
                        "surah": self.session["surah"],
                        "ayah": completed_ayah,
                        "next_ayah": next_ayah
                    })
                    if not success:
                        self._is_connected = False
                        return

        
        # 🔧 FIX: No overlap - consume entire processed buffer to prevent lag
        # Old audio was being re-processed causing ayah mismatch
        self._consume_buffer(slice_end)  # Consume ALL processed audio
    
    def _consume_buffer(self, samples: int):
        """Remove processed samples from buffer"""
        if samples <= 0:
            return
        self.session["audio_buffer"] = self.session["audio_buffer"][samples:]
        self.session["buffer_duration"] = len(self.session["audio_buffer"]) / self.sample_rate
    
    async def _handle_stop(self, message: dict):
        """Handle session stop"""
        ayah_number = self.session.get("current_ayah", 1)
        final_word = self.session.get("current_word", 1)
        final_location = f"{self.session.get('surah', 36)}:{ayah_number}:{final_word}"
        self.session["location"] = final_location
        
        wsm = recitation_to_word_status_map(self.session["session_id"])
        stats = calculate_stats_from_recitation(self.session["session_id"])
        
        # Get time stats
        recite_time_seconds = 0
        time_stats = {}
        if self.session.get("session_id") in tarteel_time_trackers:
            tracker = tarteel_time_trackers[self.session["session_id"]]
            recite_time_seconds = tracker.get_recite_time()
            time_stats = tracker.get_stats()
            del tarteel_time_trackers[self.session["session_id"]]
        
        # Get page stats
        start_page = None
        end_page = None
        pages_read = 0
        if self.session.get("page_tracker"):
            pt = self.session["page_tracker"]
            page_stats = pt.get_stats()
            start_page = page_stats.get("start_page")
            end_page = page_stats.get("end_page")
            pages_read = page_stats.get("pages_read", 0)
        
        # Save to Supabase
        try:
            await self.supabase_client.save_session(
                session_id=self.session.get("session_id"),
                user_name=self.session.get("user_name", "anonymous"),
                surah_id=self.session.get("surah", 36),
                ayah=ayah_number,
                matched=stats.get("accuracy", 0.0),
                errors=0.0,
                skipped=0.0,
                position=final_word - 1,
                location=final_location,
                mode=self.session.get("mode", "surah"),
                page_number=self.session.get("page_number"),
                juz_number=self.session.get("juz_number"),
                user_uuid=self.session.get("user_uuid"),
                word_status_map=wsm,
                status="completed",
                recite_time_seconds=recite_time_seconds,
                time_stats=time_stats,
                start_page=start_page,
                end_page=end_page,
                pages_read=pages_read
            )
            print(f"[SUPABASE] Session completed - location: {final_location}")
            
            # 📊 Update user profile stats (engagement time, ayahs, sessions)
            if self.session.get("user_uuid"):
                ayahs_count = len(stats.get("word_status_map", {}).keys()) if stats.get("word_status_map") else 0
                await self.supabase_client.update_user_stats(
                    user_uuid=self.session["user_uuid"],
                    recite_time_seconds=recite_time_seconds,
                    ayahs_read=ayahs_count,
                    sessions_count=1
                )
        except Exception as e:
            print(f"[WARN] Failed to save session: {e}")
        
        # ⚡ MEMORY CLEANUP: Remove session tracker to prevent memory leaks
        session_id = self.session.get("session_id")
        if session_id and session_id in tarteel_time_trackers:
            del tarteel_time_trackers[session_id]
            print(f"[CLEANUP] Removed time tracker for session {session_id}")
        
        try:
            await self.websocket.send_json({
                "type": "summary",
                "ayah": ayah_number,
                "matched": stats.get("accuracy", 0.0),
                "errors": 0.0,
                "skipped": 0.0,
                "expected_ayah": self.session.get("expected_ayah", 1),
            })
            
            await self.websocket.send_json({"type": "info", "message": "Recording stopped."})
        except Exception as e:
            print(f"[WS] send failed on stop: {e}")
        
        try:
            await self.websocket.close()
        except:
            pass
    
    async def _handle_pause(self, message: dict):
        """Handle session pause"""
        self.session["status"] = "paused"
        self.session["paused_at"] = time.time()
        
        if self.word_processor:
            current_ayah = self.word_processor.current_ayah
            current_word = self.word_processor.current_word_index + 1
        else:
            current_ayah = self.session.get("current_ayah", 1)
            current_word = self.session.get("current_word", 1)
        
        current_location = f"{self.session.get('surah', 1)}:{current_ayah}:{current_word}"
        self.session["location"] = current_location
        self.session["current_ayah"] = current_ayah
        self.session["current_word"] = current_word
        
        print(f"⏸️ Session paused at {current_location}")
        
        # Save to Supabase
        try:
            wsm = recitation_to_word_status_map(self.session["session_id"])
            stats = calculate_stats_from_recitation(self.session["session_id"])
            
            recite_time_seconds = 0
            time_stats = {}
            if self.session.get("session_id") in tarteel_time_trackers:
                tracker = tarteel_time_trackers[self.session["session_id"]]
                recite_time_seconds = tracker.get_recite_time()
                time_stats = tracker.get_stats()
            
            start_page = None
            end_page = None
            pages_read = 0
            if self.session.get("page_tracker"):
                pt = self.session["page_tracker"]
                page_stats = pt.get_stats()
                start_page = page_stats.get("start_page")
                end_page = page_stats.get("end_page")
                pages_read = page_stats.get("pages_read", 0)
            
            await self.supabase_client.save_session(
                session_id=self.session["session_id"],
                user_name=self.session.get("user_name", "anonymous"),
                surah_id=self.session.get("surah", 1),
                ayah=current_ayah,
                matched=stats.get("accuracy", 0.0),
                errors=0.0,
                skipped=0.0,
                position=current_word - 1,
                location=current_location,
                mode=self.session.get("mode", "surah"),
                page_number=self.session.get("page_number"),
                juz_number=self.session.get("juz_number"),
                user_uuid=self.session.get("user_uuid"),
                word_status_map=wsm,
                status="paused",
                recite_time_seconds=recite_time_seconds,
                time_stats=time_stats,
                start_page=start_page,
                end_page=end_page,
                pages_read=pages_read
            )
            print(f"💾 Session saved to Supabase on PAUSE")
            
            # 📊 Update user profile stats on PAUSE too
            if self.session.get("user_uuid"):
                ayahs_count = len(wsm.keys()) if wsm else 0
                await self.supabase_client.update_user_stats(
                    user_uuid=self.session["user_uuid"],
                    recite_time_seconds=recite_time_seconds,
                    ayahs_read=ayahs_count,
                    sessions_count=0  # Don't increment session count on pause
                )
        except Exception as e:
            print(f"⚠️ Failed to save session on pause: {e}")
        
        try:
            await self.websocket.send_json({
                "type": "paused",
                "session_id": self.session.get("session_id"),
                "surah": self.session.get("surah", 1),
                "ayah": current_ayah,
                "word": current_word,
                "position": current_word - 1,
                "location": current_location,
                "expected_ayah": self.session.get("expected_ayah", 1),
                "message": "Recitation paused"
            })
        except Exception as e:
            print(f"[WS] send failed on pause: {e}")
            self._is_connected = False
    
    async def _handle_resume(self, message: dict):
        """Handle session resume"""
        self.session["status"] = "active"
        paused_duration = time.time() - self.session.get("paused_at", time.time())
        print(f"▶️ Session resumed after {paused_duration:.1f}s pause")
        
        wsm = recitation_to_word_status_map(self.session["session_id"])
        
        try:
            await self.websocket.send_json({
                "type": "resumed",
                "session_id": self.session.get("session_id"),
                "surah": self.session.get("surah", 1),
                "ayah": self.session.get("current_ayah", 1),
                "word": self.session.get("current_word", 1),
                "position": self.session.get("current_word", 1) - 1,
                "location": self.session.get("location", "1:1:1"),
                "expected_ayah": self.session.get("expected_ayah", 1),
                "word_status_map": wsm,
                "message": "Recitation resumed"
            })
        except Exception as e:
            print(f"[WS] send failed on resume: {e}")
            self._is_connected = False
    
    async def _handle_continue(self, message: dict):
        """Handle continue from different WebSocket"""
        continue_session_id = message.get("session_id")
        if not continue_session_id:
            try:
                await self.websocket.send_json({
                    "type": "error",
                    "message": "session_id required for continue"
                })
            except Exception as e:
                print(f"[WS] send failed: {e}")
                self._is_connected = False
            return
        
        saved_data = get_session_metadata(continue_session_id)
        if not saved_data:
            try:
                await self.websocket.send_json({
                    "type": "error",
                    "message": f"Session {continue_session_id} not found"
                })
            except Exception as e:
                print(f"[WS] send failed: {e}")
                self._is_connected = False
            return
        
        # Restore session
        self.session["session_id"] = continue_session_id
        self.session["surah"] = saved_data.get("surah", 36)
        
        location = saved_data.get("location", f"{self.session['surah']}:1:1")
        self.session["location"] = location
        loc_parts = location.split(":")
        if len(loc_parts) >= 3:
            self.session["current_ayah"] = int(loc_parts[1])
            self.session["current_word"] = int(loc_parts[2])
        
        self.session["mode"] = saved_data.get("mode", "surah")
        self.session["user_uuid"] = saved_data.get("user_uuid")
        self.session["status"] = "active"
        
        # Ayah words from Flutter
        self.session["ayah_words"] = message.get("ayah_words", {})
        if self.session["ayah_words"]:
            self.session["ayah_words"] = {int(k): v for k, v in self.session["ayah_words"].items()}
        
        # Initialize word processor
        self.word_processor = self.WordProcessorClass(self.text_aligner)
        if self.session.get("ayah_words"):
            self.word_processor.set_ayah_words_from_flutter(self.session["ayah_words"])
        await self.word_processor.load_ayah_words(self.session["surah"], self.session["current_ayah"])
        
        wsm = recitation_to_word_status_map(continue_session_id)
        stats = calculate_stats_from_recitation(continue_session_id)
        
        try:
            await self.websocket.send_json({
                "type": "continued",
                "session_id": continue_session_id,
                "surah": self.session["surah"],
                "ayah": self.session["current_ayah"],
                "word": self.session["current_word"],
                "location": self.session["location"],
                "mode": self.session["mode"],
                "word_status_map": wsm,
                "stats": stats,
                "message": f"Session continued from {self.session['location']}"
            })
        except Exception as e:
            print(f"[WS] send failed on continue: {e}")
            self._is_connected = False
    
    async def _handle_disconnect(self):
        """Handle WebSocket disconnect - save session"""
        print("/ws/recite disconnected")
        
        if not self.session or not self.session.get("session_id"):
            return
        
        try:
            total_ayahs = len(self.session.get("verses", []))
            
            if self.word_processor:
                current_ayah = self.word_processor.current_ayah
                current_word = self.word_processor.current_word_index + 1
            else:
                highest_ayah, highest_word = get_highest_position_from_recitation(self.session.get("session_id"))
                if highest_ayah > 1 or highest_word > 1:
                    current_ayah = highest_ayah
                    current_word = highest_word
                else:
                    current_ayah = self.session.get("current_ayah", 1)
                    current_word = self.session.get("current_word", 1)
            
            final_status = "completed" if total_ayahs > 0 and current_ayah >= total_ayahs else "paused"
            
            start_page = None
            end_page = None
            pages_read = 0
            if self.session.get("page_tracker"):
                pt = self.session["page_tracker"]
                page_stats = pt.get_stats()
                start_page = page_stats.get("start_page")
                end_page = page_stats.get("end_page")
                pages_read = page_stats.get("pages_read", 0)
            
            final_location = f"{self.session.get('surah', 1)}:{current_ayah}:{current_word}"
            
            wsm = recitation_to_word_status_map(self.session["session_id"])
            stats = calculate_stats_from_recitation(self.session["session_id"])
            
            recite_time_seconds = 0
            time_stats = {}
            if self.session["session_id"] in tarteel_time_trackers:
                tracker = tarteel_time_trackers[self.session["session_id"]]
                recite_time_seconds = int(tracker.get_recite_time())
                time_stats = tracker.get_stats()
            
            await self.supabase_client.save_session(
                session_id=self.session["session_id"],
                user_name=self.session.get("user_name", "anonymous"),
                surah_id=self.session.get("surah", 1),
                ayah=current_ayah,
                matched=stats.get("accuracy", 0.0),
                errors=0.0,
                skipped=0.0,
                position=current_word - 1,
                location=final_location,
                mode=self.session.get("mode", "surah"),
                page_number=self.session.get("page_number"),
                juz_number=self.session.get("juz_number"),
                user_uuid=self.session.get("user_uuid"),
                word_status_map=wsm,
                status=final_status,
                recite_time_seconds=recite_time_seconds,
                time_stats=time_stats,
                start_page=start_page,
                end_page=end_page,
                pages_read=pages_read
            )
            
            print(f"✅ Session saved on disconnect: {final_status}")
            
            # Cleanup
            if self.redis_client.is_available():
                self.redis_client.client.delete(f"{self.session['session_id']}-q")
                self.redis_client.client.delete(f"{self.session['session_id']}-r")
            
            if self.session["session_id"] in tarteel_time_trackers:
                del tarteel_time_trackers[self.session["session_id"]]
                
        except Exception as e:
            import traceback
            print(f"⚠️ Failed to save session on disconnect: {e}")
            print(f"   Traceback: {traceback.format_exc()}")
