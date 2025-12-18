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
from typing import Dict
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import numpy as np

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
        self.chunk_duration = 1.5  # 🔧 INCREASED from 0.8s - Whisper needs longer audio for accuracy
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
        }
    
    async def handle(self):
        """Main WebSocket handler loop"""
        await self.websocket.accept()
        
        try:
            while True:
                raw = await self.websocket.receive_text()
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
                    await self.websocket.send_json({
                        "type": "heartbeat_ack",
                        "timestamp": time.time()
                    })
                else:
                    await self.websocket.send_json({
                        "type": "error",
                        "message": f"Unknown message type: {mtype}"
                    })
        
        except WebSocketDisconnect:
            await self._handle_disconnect()
        except Exception as e:
            import traceback
            print(f"/ws/recite error: {e}")
            print(f"Traceback: {traceback.format_exc()}")
            try:
                await self.websocket.send_json({"type": "error", "message": str(e)})
            except:
                pass
    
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
        if self.session.get("ayah_words"):
            self.word_processor.set_ayah_words_from_flutter(self.session["ayah_words"])
        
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
        
        if self.get_or_create_tracker:
            self.session["duration_tracker"] = self.get_or_create_tracker(self.session["session_id"], "free")
        
        print(f"🚀 Session {self.session['session_id']}: Surah {self.session['surah']}, Ayah {self.session['current_ayah']}")
        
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
        self.session["enable_audio_enhancement"] = bool(message.get("enable_audio_enhancement", False))
    
    async def _handle_audio(self, message: dict):
        """Handle incoming audio data"""
        b64 = message.get("data")
        if not b64:
            return
        
        audio_bytes = base64.b64decode(b64)
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
        audio_float = (audio_array.astype(np.float32) / 32768.0).tolist()
        self.session["audio_buffer"].extend(audio_float)
        
        max_buffer_samples = int(self.sample_rate * self.session.get("max_buffer_duration", 3.0))
        if len(self.session["audio_buffer"]) > max_buffer_samples:
            self.session["audio_buffer"] = self.session["audio_buffer"][-max_buffer_samples:]
        
        self.session["buffer_duration"] = len(self.session["audio_buffer"]) / self.sample_rate
        
        await self._process_buffer()
    
    async def _process_buffer(self):
        """Process audio buffer and emit progress"""
        buffer_samples = len(self.session["audio_buffer"])
        if buffer_samples == 0:
            return
        
        buffer_duration = buffer_samples / self.sample_rate
        self.session["buffer_duration"] = buffer_duration
        
        queue_min_duration = self.session.get("queue_min_duration", 0.5)
        if buffer_duration < queue_min_duration:
            return
        
        if buffer_samples < self.required_samples:
            return
        
        max_chunk_seconds = min(
            self.session.get("max_chunk_duration", 3.0),
            self.session.get("max_buffer_duration", 3.0)
        )
        chunk_seconds = min(buffer_duration, max_chunk_seconds)
        slice_end = max(self.required_samples, int(chunk_seconds * self.sample_rate))
        slice_end = min(slice_end, buffer_samples)
        
        audio_chunk = np.array(self.session["audio_buffer"][:slice_end], dtype=np.float32)
        
        # VAD check
        has_speech = self.vad_service.detect_speech(audio_chunk, self.sample_rate)
        
        # Time tracking
        chunk_duration_secs = len(audio_chunk) / self.sample_rate
        if self.session.get("session_id") in tarteel_time_trackers:
            tarteel_time_trackers[self.session["session_id"]].on_audio_chunk(has_speech, chunk_duration_secs)
        
        if not has_speech:
            if self.session.get("silence_since") is None:
                self.session["silence_since"] = time.time()
            self.session["silence_streak"] = self.session.get("silence_streak", 0) + 1
            if self.session["silence_streak"] >= 4:
                self.vad_service.tighten()
            self._consume_buffer(max(1, min(slice_end // 2, int(self.sample_rate * 0.6))))
            return
        
        self.session["silence_streak"] = 0
        self.vad_service.relax(1.02)
        self.session["silence_since"] = None
        
        # Audio enhancement
        enhanced_audio = audio_chunk
        if self.audio_enhancer and self.session.get("enable_audio_enhancement", False):
            try:
                enhanced_audio = self.audio_enhancer.enhance_audio(audio_chunk, self.sample_rate)
            except:
                enhanced_audio = audio_chunk
        
        # Transcription - Simple and reliable
        result = self.whisper_service.transcribe(enhanced_audio, language="ar", return_diagnostics=True)
        if isinstance(result, dict):
            transcription = result.get("text")
        else:
            transcription = result


        
        if not transcription:
            self.session["miss_streak"] = self.session.get("miss_streak", 0) + 1
            self._consume_buffer(max(1, min(slice_end // 3, int(self.sample_rate * 1.0))))
            return
        
        self.session["miss_streak"] = 0
        print(f"🎤 Transcription: '{transcription[:50]}..'" if len(transcription) > 50 else f"🎤 Transcription: '{transcription}'")
        
        # Word-by-word processing
        if self.word_processor:
            word_results = self.word_processor.process_transcript_words(transcription)
            
            for word_result in word_results:
                word_status = word_result["status"]
                word_ayah = word_result["ayah"]
                word_idx = word_result["word_index"]
                similarity = word_result.get("similarity", 0.0)
                
                # 🔧 REMOVED: Old filter that skipped mismatched words
                # This was preventing red color from appearing in frontend
                # Now ALL statuses are sent (matched=green, close=green, mismatched=red)

                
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
                
                await self.websocket.send_json({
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
            
            # Check ayah completion
            if word_results and word_results[-1]["is_complete"]:
                completed_ayah = self.word_processor.current_ayah
                next_ayah = completed_ayah + 1
                total_ayahs = len(self.session.get("verses", []))
                
                # 🔧 FIX: Check if next ayah exists before loading
                if total_ayahs > 0 and next_ayah > total_ayahs:
                    # Surah is complete!
                    print(f"✅ Surah {self.session['surah']} completed! (Ayah {completed_ayah}/{total_ayahs})")
                    
                    await self.websocket.send_json({
                        "type": "surah_complete",
                        "surah": self.session["surah"],
                        "total_ayahs": total_ayahs,
                        "ayah": completed_ayah,
                        "message": f"Surah {self.session['surah']} completed!"
                    })
                else:
                    # Load next ayah
                    await self.word_processor.load_ayah_words(self.session["surah"], next_ayah)
                    
                    self.session["location"] = f"{self.session['surah']}:{next_ayah}:1"
                    self.session["current_ayah"] = next_ayah
                    self.session["current_word"] = 1
                    
                    await self.websocket.send_json({
                        "type": "ayah_complete",
                        "surah": self.session["surah"],
                        "ayah": completed_ayah,
                        "next_ayah": next_ayah
                    })

        
        # Consume buffer
        overlap_keep = int(self.sample_rate * self.session.get("success_overlap", 0.5))
        overlap_keep = min(overlap_keep, slice_end // 2)
        self._consume_buffer(max(1, slice_end - overlap_keep))
    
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
        except Exception as e:
            print(f"[WARN] Failed to save session: {e}")
        
        await self.websocket.send_json({
            "type": "summary",
            "ayah": ayah_number,
            "matched": stats.get("accuracy", 0.0),
            "errors": 0.0,
            "skipped": 0.0,
            "expected_ayah": self.session.get("expected_ayah", 1),
        })
        
        await self.websocket.send_json({"type": "info", "message": "Recording stopped."})
        await self.websocket.close()
    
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
        except Exception as e:
            print(f"⚠️ Failed to save session on pause: {e}")
        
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
    
    async def _handle_resume(self, message: dict):
        """Handle session resume"""
        self.session["status"] = "active"
        paused_duration = time.time() - self.session.get("paused_at", time.time())
        print(f"▶️ Session resumed after {paused_duration:.1f}s pause")
        
        wsm = recitation_to_word_status_map(self.session["session_id"])
        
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
    
    async def _handle_continue(self, message: dict):
        """Handle continue from different WebSocket"""
        continue_session_id = message.get("session_id")
        if not continue_session_id:
            await self.websocket.send_json({
                "type": "error",
                "message": "session_id required for continue"
            })
            return
        
        saved_data = get_session_metadata(continue_session_id)
        if not saved_data:
            await self.websocket.send_json({
                "type": "error",
                "message": f"Session {continue_session_id} not found"
            })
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
