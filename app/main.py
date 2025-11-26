import asyncio
import base64
import json
import os
import time
from typing import Dict, List, Optional

import httpx
import numpy as np
import torch
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from .api_models import (
    LastSessionResponse,
    MushafPageResponse,
    RootResponse,
    StartSessionResponse,
    WebsocketCatalogResponse,
    WebsocketChannel,
)
from .swagger_docs import get_websocket_catalog, setup_custom_openapi
from .whisper_service import WhisperService
from .text_alignment import TextAligner
from .vad_service import VADService
from .supabase_client import SupabaseClient
from .word_processor import WordProcessor
from .jwt_validator import extract_user_from_query_params, extract_user_from_message
from .redis_client import redis_client
from .location_parser import Location, LocationParser, SetoranMode
from .core.redis_session_manager import RedisSessionManager
from .core.status_helper import get_word_status
from .api import session_router
from .setoran_helper import SetoranHelper

# Audio Quality & Tajweed Modules
try:
    from .audio.quality_analyzer import AudioQualityAnalyzer
    from .audio.enhancer import AudioEnhancer
    from .audio.noise_classifier import NoiseClassifier
    from .audio.stream_monitor import AudioStreamMonitor
    AUDIO_QUALITY_AVAILABLE = True
except ImportError as e:
    print(f"[WARN] Audio quality modules not available: {e}")
    AUDIO_QUALITY_AVAILABLE = False

try:
    from .tajweed.analyzer import TajweedAnalyzer
    from .tajweed.makharij_analyzer import MakhrijAnalyzer
    TAJWEED_AVAILABLE = True
except ImportError as e:
    print(f"[WARN] Tajweed analysis modules not available: {e}")
    TAJWEED_AVAILABLE = False

# Load environment variables
load_dotenv()

app = FastAPI(title="Qurani Recitation API")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include REST API routers
app.include_router(session_router)

# Initialize core services
model_path = os.getenv("MODEL_PATH", r"D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani\app\whisper-base-ar-quran")
whisper_service = WhisperService(model_path=model_path)
text_aligner = TextAligner()
vad_service = VADService()
supabase_client = SupabaseClient()

# Initialize word processor for per-word processing
word_processor_instances = {}  # session_id -> WordProcessor

# Initialize Redis session manager
redis_session_manager = RedisSessionManager(redis_client)

# ✅ NEW: Initialize Quran preloader
quran_preloader = None

# Initialize setoran helper for surat/juz/halaman modes
setoran_helper = SetoranHelper()

# ✅ NEW: Startup event to preload Quran data
@app.on_event("startup")
async def startup_event():
    global quran_preloader
    
    print("=" * 70)
    print("🚀 Starting Cuda Qurani Backend")
    print("=" * 70)
    
    # Import here to avoid circular dependency
    from .core.quran_preloader import QuranPreloader
    from supabase import create_client
    import os
    
    # Create actual Supabase client for QuranPreloader
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    
    if supabase_url and supabase_key:
        supabase = create_client(supabase_url, supabase_key)
        # Initialize Quran preloader with actual Supabase client
        quran_preloader = QuranPreloader(redis_client, supabase)
    else:
        print("⚠️ Supabase credentials not found, skipping Quran preloader")
        quran_preloader = None
        return
    
    # ✅ CHANGED: NO PRELOAD! Use lazy loading instead
    print("✅ Quran Preloader initialized (lazy loading mode)")
    print("   → Surahs will be loaded on-demand when users recite")
    print("   → Cached for instant access by other users")
    
    # OPTIONAL: Preload most common surahs (Al-Fatihah, Al-Baqarah, Yasin)
    # Uncomment if you want to preload popular surahs at startup:
    # print("📖 Preloading popular surahs...")
    # for surah_num in [1, 2, 36, 67, 78]:
    #     await quran_preloader.ensure_surah_loaded(surah_num)
    
    # Skip old preload logic - No stats since nothing loaded yet
    print("=" * 70)
    print("✅ Backend Ready!")
    print("   Quran Cache: Lazy loading mode (load on-demand)")
    print("=" * 70)

# ✅ LAZY LOADING: Helper functions now async
async def get_expected_word(surah: int, ayah: int, word_index: int) -> str | None:
    """Get expected word from Redis cache with lazy load (1-5ms if cached)"""
    if quran_preloader:
        return await quran_preloader.get_word(surah, ayah, word_index)
    return None

async def get_ayah_words_fast(surah: int, ayah: int, word_count: int) -> list[str]:
    """Get all words for an ayah with lazy load (5-10ms if cached)"""
    if quran_preloader:
        return await quran_preloader.get_ayah_words(surah, ayah, word_count)
    return []

# Initialize audio quality and Tajweed services
if AUDIO_QUALITY_AVAILABLE:
    audio_quality_analyzer = AudioQualityAnalyzer(
        min_snr_db=10.0,
        min_volume_db=-30.0,
        max_volume_db=-3.0,
        min_clarity_score=60.0
    )
    audio_enhancer = AudioEnhancer(
        enable_noise_reduction=True,
        enable_normalization=True,
        enable_highpass=True,
        enable_voice_enhancement=False  # Experimental
    )
    noise_classifier = NoiseClassifier()
    print("[OK] Audio Quality & Enhancement modules loaded")
else:
    audio_quality_analyzer = None
    audio_enhancer = None
    noise_classifier = None

if TAJWEED_AVAILABLE:
    tajweed_analyzer = TajweedAnalyzer()
    makharij_analyzer = MakhrijAnalyzer()
    print("[OK] Tajweed Analysis modules loaded")
else:
    tajweed_analyzer = None
    makharij_analyzer = None

# Connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, dict] = {}  # session_id -> data
        self.websocket_sessions: Dict[WebSocket, str] = {}  # websocket -> session_id
    
    async def connect(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        self.websocket_sessions[websocket] = session_id
        if session_id in self.active_connections:
            self.active_connections[session_id]["websocket"] = websocket
    
    def disconnect(self, websocket: WebSocket):
        if websocket in self.websocket_sessions:
            session_id = self.websocket_sessions[websocket]
            if session_id in self.active_connections:
                self.active_connections[session_id].pop("websocket", None)
            del self.websocket_sessions[websocket]

manager = ConnectionManager()

async def load_session_from_db(session_id: str) -> Optional[dict]:
    """
    Load session from database for resume functionality
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?session_id=eq.{session_id}&limit=1",
                headers=supabase_client.headers
            )
            
            if response.status_code == 200:
                sessions = response.json()
                if sessions:
                    return sessions[0]
            
            return None
    
    except Exception as e:
        print(f"❌ Error loading session: {e}")
        return None


@app.get(
    "/api/sessions/last/{user_uuid}",   
    response_model=LastSessionResponse,
    tags=["Sessions"],
    summary="Fetch user's last paused session",
    description="Returns the latest session with status=paused so the client can resume recitation.",
)
async def get_last_paused_session(user_uuid: str):
    """
    Get user's last paused session for resume functionality
    Tarteel-style: User can resume from where they left off
    """
    try:
        async with httpx.AsyncClient() as client:
            # Query last session with status = 'paused'
            response = await client.get(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?user_uuid=eq.{user_uuid}&status=eq.paused&order=updated_at.desc&limit=1",
                headers=supabase_client.headers
            )
            
            if response.status_code == 200:
                sessions = response.json()
                if sessions:
                    session = sessions[0]
                    return {
                        "success": True,
                        "session": {
                            "session_id": session["session_id"],
                            "surah_id": session["surah_id"],
                            "ayah": session["ayah"],
                            "position": session.get("position", 0),
                            "verse_status": session.get("data", {}).get("verse_status", {}),
                            "tartib_status": session.get("data", {}).get("tartib_status", {}),
                            "updated_at": session["updated_at"],
                        },
                    }

            return {
                "success": False,
                "session": None,
                "message": "No paused session found",
            }

    except Exception as e:
        return {
            "success": False,
            "session": None,
            "error": str(e),
        }


@app.get(
    "/",
    response_model=RootResponse,
    tags=["Health"],
    summary="Service health and runtime capabilities",
    description="Returns GPU readiness, loaded Whisper model metadata, and enabled feature flags.",
)
async def root():
    gpu_info = {}
    if torch.cuda.is_available():
        gpu_info = {
            "gpu_name": torch.cuda.get_device_name(),
            "gpu_memory_gb": round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1),
            "cuda_version": torch.version.cuda
        }
    
    model_info = whisper_service.get_model_info()
    
    return {
        "message": "Qurani Recitation API - GPU Accelerated with Audio Quality & Tajweed Analysis",
        "status": "running",
        "gpu_required": True,
        "gpu_available": torch.cuda.is_available(),
        "device": str(whisper_service.device),
        "gpu_info": gpu_info,
        "model_info": model_info,
        "target_latency": "< 1.5 seconds",
        "precision": "float16 (mixed precision)",
        "features": {
            "audio_quality_analysis": AUDIO_QUALITY_AVAILABLE,
            "audio_enhancement": AUDIO_QUALITY_AVAILABLE,
            "tajweed_detection": TAJWEED_AVAILABLE,
            "makharij_analysis": TAJWEED_AVAILABLE,
            "real_time_quality_alerts": AUDIO_QUALITY_AVAILABLE,
            "tartib_sequence_tracking": True
        },
        "new_features": [
            "✨ Audio Quality Analysis (SNR, Volume, Clarity)",
            "🔊 Noise Reduction & Enhancement",
            "📖 Tajweed Rules Detection (Ghunnah, Qalqalah, Madd)",
            "🗣️ Makharij (Pronunciation Points) Analysis",
            "🚨 Real-time Audio Quality Alerts"
        ]
    }


@app.post(
    "/live/start/{surah_id}/{ayah}",
    response_model=StartSessionResponse,
    tags=["Sessions"],
    summary="Create a new live recitation session",
    description="Initializes server-side buffers and returns the sessionId that clients use when opening WebSocket streams.",
)
async def start_session(surah_id: int, ayah: int, request: dict):
    """Start new recitation session - compatible with Flutter frontend"""
    session_id = str(int(time.time()))
    
    # Store session data
    manager.active_connections[session_id] = {
        "surah": surah_id,
        "ayah": ayah,
        "audio_buffer": [],
        "transcription": "",
        "session_id": session_id,
        "user_id": request.get("user_id", "anonymous")
    }
    
    return {
        "sessionId": session_id,
        "surah_id": surah_id,
        "ayah": ayah,
        "message": f"Session started for Surah {surah_id}, Ayah {ayah}"
    }


@app.websocket("/ws/live/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await manager.connect(websocket, session_id)
    
    # Send connection acknowledgment
    await websocket.send_json({
        "type": "connection_ack",
        "session_id": session_id,
        "message": "WebSocket connected successfully"
    })
    
    try:
        while True:
            # Receive message from client (can be JSON or binary audio data)
            try:
                data = await websocket.receive_text()
                message = json.loads(data)
                msg_type = message.get("type")
            except:
                # Handle binary audio data
                audio_data = await websocket.receive_bytes()
                await process_audio_binary(websocket, session_id, audio_data)
                continue
            
            if msg_type == "connect":
                # Flutter client connecting
                await websocket.send_json({
                    "type": "session_connected",
                    "session_id": session_id,
                    "message": "Ready for audio"
                })
            
            elif msg_type == "audio_chunk":
                # Process audio chunk
                audio_data = message.get("audio_data")
                if audio_data:
                    await process_audio_chunk_b64(websocket, session_id, audio_data)
            
            elif msg_type == "final_transcript":
                # Process final transcript from Flutter
                transcript = message.get("transcript")
                if transcript:
                    await process_transcript(websocket, session_id, transcript)
            
            elif msg_type == "heartbeat":
                # Respond to heartbeat
                await websocket.send_json({
                    "type": "heartbeat_ack",
                    "timestamp": time.time()
                })
    
    except WebSocketDisconnect:
        manager.disconnect(websocket)
        print("Client disconnected")
    except Exception as e:
        print(f"Error: {e}")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })
        manager.disconnect(websocket)


async def process_audio_binary(websocket: WebSocket, session_id: str, audio_data: bytes):
    """Process binary audio data from WebSocket"""
    try:
        # ✅ Validate buffer size
        if len(audio_data) == 0:
            return
        
        if len(audio_data) % 2 != 0:
            # Pad with zero byte
            audio_data += b'\x00'
            print(f"⚠️ Binary audio buffer padded: {len(audio_data)} bytes")
        
        # Convert audio bytes to numpy array
        audio_array = np.frombuffer(audio_data, dtype=np.int16)
        audio_float = audio_array.astype(np.float32) / 32768.0
        # Get session data
        if session_id not in manager.active_connections:
            return
        
        session_data = manager.active_connections[session_id]
        
        # Add to buffer
        if "audio_buffer" not in session_data:
            session_data["audio_buffer"] = []
        session_data["audio_buffer"].extend(audio_float.tolist())
        
        # Process if we have enough audio (3 seconds)
        sample_rate = 16000
        chunk_duration = 3.0
        required_samples = int(sample_rate * chunk_duration)
        
        if len(session_data["audio_buffer"]) >= required_samples:
            audio_chunk = np.array(session_data["audio_buffer"][:required_samples])
            
            # Use VAD to check for speech
            has_speech = vad_service.detect_speech(audio_chunk, sample_rate)
            
            if has_speech:
                # Transcribe with Whisper GPU
                transcription = whisper_service.transcribe(audio_chunk)
                
                if transcription:
                    # Send real-time feedback to Flutter
                    await websocket.send_json({
                        "type": "partial_transcript", 
                        "transcript": transcription
                    })
                    
                    # Process alignment and send results
                    await process_transcript(websocket, session_id, transcription)
            
            # Clear processed audio from buffer
            session_data["audio_buffer"] = session_data["audio_buffer"][required_samples:]
    
    except Exception as e:
        print(f"Error processing binary audio: {e}")


async def process_audio_chunk_b64(websocket: WebSocket, session_id: str, audio_base64: str):
    """Process base64 encoded audio data"""
    try:
        # Decode base64 audio
        audio_bytes = base64.b64decode(audio_base64)
        await process_audio_binary(websocket, session_id, audio_bytes)
    except Exception as e:
        print(f"Error processing base64 audio: {e}")


async def process_transcript(websocket: WebSocket, session_id: str, transcript: str):
    """Process transcript and send results to Flutter"""
    try:
        if session_id not in manager.active_connections:
            return
            
        session_data = manager.active_connections[session_id]
        surah_id = session_data.get("surah")
        ayah = session_data.get("ayah", 1)
        
        # ✅ Require surah to be set (no default)
        if not surah_id:
            print("⚠️ No surah set for session, skipping alignment")
            return
        
        # Get reference verses
        reference_verses = await text_aligner.get_surah_verses(surah_id)
        if reference_verses:
            reference_text = reference_verses[0]["text"]
            
            # Perform word alignment
            alignment_result = text_aligner.align_words(transcript, reference_text)
            
            # Send results back to Flutter
            await websocket.send_json({
                "type": "transcript_result",
                "data": {
                    "results": alignment_result["words"],
                    "summary": {
                        "matched": alignment_result.get("matched_count", 0),
                        "total": alignment_result.get("total_count", 0)
                    }
                }
            })
            
            # Save to Supabase
            await supabase_client.save_transcript(
                session_id=session_id,
                transcript=transcript,
                is_final=True,
                user_uuid=session_data.get("user_uuid")
            )
            
    except Exception as e:
        print(f"Error processing transcript: {e}")
        await websocket.send_json({
            "type": "error",
            "message": f"Transcript processing error: {str(e)}"
        })
    """Process incoming audio chunk and send real-time feedback"""
    try:
        # Decode audio
        audio_bytes = base64.b64decode(audio_base64)
        
        # ✅ Validate buffer size
        if len(audio_bytes) == 0:
            return
        
        if len(audio_bytes) % 2 != 0:
            audio_bytes += b'\x00'
            print(f"⚠️ Audio chunk padded: {len(audio_bytes)} bytes")
        
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
        
        # Normalize to float32
        audio_float = audio_array.astype(np.float32) / 32768.0
        
        # Add to buffer
        connection_data = manager.active_connections[websocket]
        connection_data["audio_buffer"].extend(audio_float.tolist())
        
        # Check if we have enough audio for processing (e.g., 3 seconds)
        sample_rate = 16000
        chunk_duration = 3.0
        required_samples = int(sample_rate * chunk_duration)
        
        if len(connection_data["audio_buffer"]) >= required_samples:
            # Get audio chunk
            audio_chunk = np.array(connection_data["audio_buffer"][:required_samples])
            
            # Check for voice activity
            has_speech = vad_service.detect_speech(audio_chunk, sample_rate)
            
            if has_speech:
                # Transcribe with Whisper
                transcription = whisper_service.transcribe(audio_chunk)
                
                if transcription:
                    # Get reference text for current surah
                    surah_number = connection_data["surah"]
                    reference_verses = await text_aligner.get_surah_verses(surah_number)
                    
                    # Align and compare
                    alignment_result = text_aligner.align_words(
                        transcription,
                        reference_verses[0]["text"] if reference_verses else ""
                    )
                    
                    # Save transcript to Supabase
                    session_id = connection_data.get("session_id") or str(int(time.time()))
                    await supabase_client.save_transcript(
                        session_id=session_id,
                        transcript=transcription,
                        is_final=False
                    )
                    
                    # Send progress feedback
                    await websocket.send_json({
                        "type": "progress",
                        "ayah": 1,  # Demo: first verse
                        "words": alignment_result["words"],
                        "transcription": transcription
                    })
            
            # Clear processed audio from buffer
            connection_data["audio_buffer"] = connection_data["audio_buffer"][required_samples:]
    
    except Exception as e:
        print(f"Error processing audio: {e}")


async def finalize_session(websocket: WebSocket, session_id: str):
    """Finalize recitation session and calculate summary"""
    try:
        if session_id not in manager.active_connections:
            return
            
        session_data = manager.active_connections[session_id]
        
        # Calculate accuracy metrics (simplified for demo)
        summary = {
            "type": "summary",
            "matched": 85.5,
            "errors": 10.2,
            "skipped": 4.3
        }
        
        # Save to Supabase
        await supabase_client.save_session(
            session_id=session_id,
            user_id=session_data.get("user_id", "anonymous"),
            surah_id=session_data["surah"],
            ayah=session_data["ayah"],
            matched=summary["matched"],
            errors=summary["errors"],
            skipped=summary["skipped"],
            position=0
        )
        
        # Send summary to client
        await websocket.send_json(summary)
        
        # Clean up session
        del manager.active_connections[session_id]
    
    except Exception as e:
        print(f"Error finalizing session: {e}")


# New WebSocket endpoint compatible with Flutter client (start/audio/stop)
@app.websocket("/ws/recite")
async def websocket_recite(websocket: WebSocket):
    await websocket.accept()
    
    # extract user JWT tokne
    query_params = websocket.query_params
    user_info = extract_user_from_query_params(query_params)
    
    if user_info:
        user_uuid = user_info["user_uuid"]
        user_email = user_info["email"]
        print(f"✅ Authenticated: {user_email} ({user_uuid})")
    else:
        user_uuid = None
        user_email = None
        print("⚠️ No valid token - anonymous user")

    # Per-connection session state
    session = {
        "surah": None,  # ✅ No default - must be set by frontend
        "current_ayah": 1,
        "audio_buffer": [],
        "verses": [],
        "last_alignment": [],
        "verse_status": {},  # Store permanent verse statuses
        "word_status_map": {},  # ✅ NEW: Store per-word status {ayah: {word_index: status}}
        "tartib_status": {},  # 🎯 TARTIB: Track sequence evaluation (correct/skipped/unread)
        "expected_ayah": 1,  # 🎯 TARTIB: Next expected ayah in sequence (will be updated on start)
        "session_id": str(int(time.time())),  # ✅ Simple timestamp ID (no "session_" prefix)
        "user_id": user_uuid or "anonymous",  # ✅ PRIMARY: Use UUID from Supabase auth
        "user_uuid": user_uuid,  # 🆕 UUID from auth (for authenticated users)
        "user_email": user_email,  # 🆕 Email from auth (for display only)
        # 🎯 WINDOWED SEARCH CONFIG
        "window_size": 2,          # Search ±5 ayahs from expected
        "min_confidence": 0.35,     # Minimum 35% similarity to accept (LOWERED - easier to match)
        "confirmation_buffer": {},  # Buffer to confirm ayah before jumping {ayah: count}
        "confirmation_threshold": 1, # Require 3 detections (lebih stabil dari 2)
        "tie_margin": 0.05,         # 5% margin - prefer expected ayah when scores close (lebih prefer expected)
        "processing_delay": 0.0,    # ✅ FIX: No delay - kirim langsung untuk real-time feedback
        "stuck_count": 0,           # Track jika stuck di ayat yang sama
        "stuck_threshold": 0,       # Max 5x detect ayat sama sebelum reset
        "pending_queue": [],
        "pending_cooldown": {},
        "silence_since": None,
        "hold_duration": 0.0,       # ✅ FIX: No hold - emit langsung tanpa tunggu silence
        "buffer_duration": 0.0,
    }

    sample_rate = 16000
    chunk_duration = 1.5  # ⚡ Reduced from 3.0s to 1.5s for faster response
    required_samples = int(sample_rate * chunk_duration)

    # 🔄 Redis Helper - Using RedisSessionManager
    def save_session_to_redis(status="active"):
        """Save current session state to Redis for quick resume"""
        if not redis_session_manager.is_available():
            return
        
        try:
            # Get current word position from word processor
            word_proc = word_processor_instances.get(session["session_id"])
            current_position = word_proc.current_word_index if word_proc else 0
            
            # Update session location
            redis_session_manager.update_location(
                session["session_id"],
                session.get("surah"),
                session.get("current_ayah"),
                current_position
            )
            
            # Update status
            redis_session_manager.update_status(session["session_id"], status)
            
            print(f"💾 Redis saved: Ayah {session.get('current_ayah')}, Position {current_position}, Status {status}")
        except Exception as e:
            print(f"⚠️ Redis save failed: {e}")

    def evaluate_tartib(detected_ayah: int, allow_skip: bool = True) -> dict:
        """
        🎯 Evaluate tartib (sequence order) of recitation
        Returns: dict with tartib_status updates
        
        Rules:
        - If detected == expected: Mark as 'correct' (🟩)
        - If detected > expected: Mark skipped ayahs as 'skipped' (🟥), detected as 'correct'
        - If ayah already marked 'skipped': Keep it 'skipped' (permanent)
        """
        nonlocal session
        expected = session["expected_ayah"]
        tartib = session["tartib_status"]
        
        print(f"🎯 Evaluating tartib: detected={detected_ayah}, expected={expected}")
        
        if detected_ayah == expected:
            # 🟩 Correct sequence
            tartib[detected_ayah] = "correct"
            session["expected_ayah"] = detected_ayah + 1
            print(f"✅ Ayah {detected_ayah}: CORRECT (in sequence)")
            
        elif detected_ayah > expected:
            if not allow_skip:
                print(f"⏸️ Far jump detected under low confidence. Not marking skips or advancing expected.")
                # Do not modify tartib or expected on low-confidence far jumps
            else:
                # 🟥 Skipped ayahs detected
                for i in range(expected, detected_ayah):
                    if tartib.get(i) != "correct":
                        tartib[i] = "skipped"
                        print(f"❌ Ayah {i}: SKIPPED (jumped over)")
                
                tartib[detected_ayah] = "correct"
                session["expected_ayah"] = detected_ayah + 1
                print(f"✅ Ayah {detected_ayah}: CORRECT (but some ayahs skipped)")
            
        else:  # detected < expected
            # Ayah read out of order (going backwards)
            if tartib.get(detected_ayah) == "skipped":
                print(f"❌ Ayah {detected_ayah}: REMAINS SKIPPED (read too late)")
                # Status stays 'skipped' (permanent rule)
            elif tartib.get(detected_ayah) != "correct":
                tartib[detected_ayah] = "correct"
                print(f"✅ Ayah {detected_ayah}: CORRECT (read backwards but not previously skipped)")
        
        session["tartib_status"] = tartib
        return {"tartib_status": tartib, "expected_ayah": session["expected_ayah"]}

    async def process_buffer_and_emit_progress():
        nonlocal session

        async def maybe_emit_pending(force: bool = False) -> bool:
            queue = session.get("pending_queue") or []
            if not queue:
                return False

            pending = queue[0]
            hold = session.get("hold_duration", 3.0)
            now = time.time()
            silence_since = session.get("silence_since")

            ready = force
            if not ready and silence_since is not None:
                since_mark = max(pending.get("last_update", now), silence_since)
                ready = (now - since_mark) >= hold

            if not ready:
                return False

            delay_until = pending.get("delay_until")
            if delay_until and now < delay_until:
                if force:
                    await asyncio.sleep(delay_until - now)
                    now = time.time()
                else:
                    return False

            print(f"📤 Emitting ayah {pending['ayah']} after hold {hold:.1f}s")
            try:
                await websocket.send_json(pending["payload"])
                print(f"✅ Successfully sent progress message for ayah {pending['ayah']}")
                print(f"   📊 verse_status_map: {pending['payload'].get('verse_status_map', {})}")
            except Exception as send_error:
                print(f"❌ Failed to send message for ayah {pending['ayah']}: {send_error}")
                print(f"   WebSocket state might be closed")
                # Don't raise, just log and continue
            queue.pop(0)
            session["pending_queue"] = queue
            session.setdefault("pending_cooldown", {}).pop(pending["ayah"], None)
            session["silence_since"] = now
            return True

        buffer_samples = len(session["audio_buffer"])
        if buffer_samples == 0:
            return

        buffer_duration = buffer_samples / sample_rate
        session["buffer_duration"] = buffer_duration

        queue_min_duration = session.get("queue_min_duration", 0.8)
        if buffer_duration < queue_min_duration:
            return

        if buffer_samples < required_samples:
            return

        max_chunk_seconds = session.get("max_chunk_duration", 3.0)
        max_chunk_seconds = min(max_chunk_seconds, session.get("max_buffer_duration", 4.5))
        chunk_seconds = min(buffer_duration, max_chunk_seconds)
        slice_end = max(required_samples, int(chunk_seconds * sample_rate))
        slice_end = min(slice_end, buffer_samples)

        audio_chunk = np.array(session["audio_buffer"][:slice_end], dtype=np.float32)

        def consume_buffer(samples: int):
            if samples <= 0:
                return
            session["audio_buffer"] = session["audio_buffer"][samples:]
            session["buffer_duration"] = len(session["audio_buffer"]) / sample_rate

        has_speech = vad_service.detect_speech(audio_chunk, sample_rate)

        if not has_speech:
            if session.get("silence_since") is None:
                session["silence_since"] = time.time()
            await maybe_emit_pending()
            session["silence_streak"] = session.get("silence_streak", 0) + 1
            if session["silence_streak"] >= 4:
                vad_service.tighten()
            consume_buffer(max(1, min(slice_end // 2, int(sample_rate * 0.6))))
            return

        session["silence_streak"] = 0
        vad_service.relax(1.02)
        session["silence_since"] = None

        # 🎙️ NEW: Audio quality check BEFORE transcription
        audio_quality_result = None
        if AUDIO_QUALITY_AVAILABLE and audio_quality_analyzer:
            audio_quality_result = audio_quality_analyzer.analyze_quality(audio_chunk, sample_rate)
            
            # Send quality warning if audio is not optimal
            if not audio_quality_result["optimal_for_recognition"]:
                # Create stream monitor if not exists
                if "audio_monitor" not in session:
                    session["audio_monitor"] = AudioStreamMonitor(
                        alert_threshold=3,
                        history_size=20
                    )
                
                # Monitor and send alerts
                await session["audio_monitor"].monitor_chunk(
                    websocket,
                    audio_quality_result,
                    time.time()
                )
                
                # Log quality issue
                print(f"⚠️ Audio quality warning: {audio_quality_result['primary_issue']}")
                print(f"   SNR: {audio_quality_result['snr_db']:.2f} dB, Volume: {audio_quality_result['volume_db']:.2f} dB")
                
                # Still process but with caution (don't reject immediately)
        
        # 🔊 NEW: Audio enhancement BEFORE transcription (optional)
        enhanced_audio = audio_chunk
        if AUDIO_QUALITY_AVAILABLE and audio_enhancer and session.get("enable_audio_enhancement", True):
            try:
                enhanced_audio = audio_enhancer.enhance_audio(audio_chunk, sample_rate)
                print(f"✨ Audio enhanced (noise reduction + normalization)")
            except Exception as e:
                print(f"⚠️ Audio enhancement failed: {e}")
                enhanced_audio = audio_chunk
        
        result = whisper_service.transcribe(enhanced_audio, language="ar", return_diagnostics=True)
        if isinstance(result, dict):
            transcription = result.get("text")
            diagnostics = result.get("diagnostics", {}) or {}
        else:
            transcription = result
            diagnostics = getattr(whisper_service, "last_diagnostics", {}) or {}

        diagnostics.setdefault("timestamp", time.time())
        diagnostics.setdefault("buffer_duration", buffer_duration)
        diagnostics.setdefault("avg_logprob", None)

        if not transcription:
            session["miss_streak"] = session.get("miss_streak", 0) + 1
            session.setdefault("rejection_log", []).append(diagnostics)
            session["rejection_log"] = session["rejection_log"][-10:]
            if session["miss_streak"] >= 2:
                vad_service.tighten()
                session["dynamic_min_confidence"] = min(0.85, session.get("dynamic_min_confidence", session["min_confidence"]) + 0.05)
            print(f"❌ Transcription rejected ({diagnostics.get('rejected_reason')})")
            consume_buffer(max(1, min(slice_end // 3, int(sample_rate * 1.0))))
            return

        session["last_transcription_diag"] = diagnostics
        if diagnostics.get("fallback_used"):
            print(f"ℹ️ Whisper fallback used due to {diagnostics.get('rejected_reason')}")
        if session.get("miss_streak"):
            vad_service.relax()
            session["dynamic_min_confidence"] = max(
                session.get("base_min_confidence", session["min_confidence"]),
                session.get("dynamic_min_confidence", session["min_confidence"]) - 0.03,
            )
        session["miss_streak"] = 0
        
        print(f"🎤 Transcription: '{transcription[:50]}...'" if len(transcription) > 50 else f"🎤 Transcription: '{transcription}'")
        
        # 📝 WORD-BY-WORD PROCESSING: Process transcript per kata (REAL-TIME)
        word_proc = word_processor_instances.get(session["session_id"])
        if word_proc:
            word_results = word_proc.process_transcript_words(transcription)
            
            # 🚀 INSTANT SEND: Kirim word-by-word feedback LANGSUNG tanpa delay/queue
            for word_result in word_results:
                ayah = word_result["ayah"]
                word_idx = word_result["word_index"]
                similarity = word_result["similarity"]
                
                # ✅ Convert similarity to simple status: "benar" or "salah"
                simple_status = get_word_status(similarity, threshold=0.55)
                
                # ✅ Save to Redis using RedisSessionManager
                redis_session_manager.save_word(
                    session["session_id"],
                    session["surah"],
                    ayah,
                    word_idx,
                    similarity,
                    threshold=0.55
                )
                
                await websocket.send_json({
                    "type": "word_feedback",
                    "ayah": ayah,
                    "word_index": word_idx,
                    "expected_word": word_result["expected_word"],
                    "transcribed_word": word_result["transcribed_word"],
                    "status": simple_status,  # "benar" or "salah"
                    "similarity": word_result["similarity"],
                    "total_words": word_result["total_words"],
                    "is_complete": word_result["is_complete"]
                })
                print(f"📝 Word {word_idx+1}/{word_result['total_words']}: {simple_status} (similarity: {word_result['similarity']:.2f})")
                print(f"   ✅ SENT word_feedback to frontend: ayah={ayah}, word={word_idx}, status={simple_status}")
                print(f"   💾 Saved to Redis: {session['session_id']}-q:{session['surah']}:{ayah}:{word_idx} = {simple_status}")  # ✅ NEW FORMAT
            
            # Jika ayah selesai, load ayah berikutnya
            if word_results and word_results[-1]["is_complete"]:
                completed_ayah = word_proc.current_ayah  # ✅ Save before update!
                next_ayah = completed_ayah + 1
                
                # ✅ CRITICAL FIX: Verify sequential progression
                expected_ayah = session.get("expected_ayah", 1)
                if next_ayah != expected_ayah + 1:
                    print(f"⚠️ WARNING: next_ayah ({next_ayah}) != expected+1 ({expected_ayah+1})")
                
                print(f"✅ Ayah {completed_ayah} COMPLETE! Loading next ayah {next_ayah}...")
                
                # ✅ Update session state BEFORE loading next ayah
                session["current_ayah"] = next_ayah
                session["expected_ayah"] = next_ayah
                session["position"] = 0  # Reset position for new ayah
                
                # Load ayah berikutnya
                await word_proc.load_ayah_words(session["surah"], next_ayah)
                print(f"📖 Loaded next ayah: {next_ayah} ({len(word_proc.reference_words)} words)")
                
                # Kirim notifikasi ayah complete ke frontend
                await websocket.send_json({
                    "type": "ayah_complete",
                    "ayah": completed_ayah,  # ✅ Use saved value!
                    "next_ayah": next_ayah
                })
                
                # ✅ CRITICAL: SKIP ayah-level alignment system
                # Word processor already handled ayah progression
                print(f"🚫 EARLY RETURN: Skipping ayah-level alignment (word processor controls progression)")
                
                # ✅ Save to Redis with updated position
                save_session_to_redis("active")
                
                consume_buffer(slice_end)
                
                # ✅ CLEAR alignment system state to prevent interference
                session["alignment_attempts"] = 0
                session["alignment_score"] = 0.0
                session["alignment_warmedup"] = False
                session["confirmation_buffer"] = {}  # ✅ NEW: Clear confirmation buffer
                session["pending_queue"] = []  # ✅ NEW: Clear pending queue
                
                return  # ✅ EXIT IMMEDIATELY - DO NOT run ayah-level code below!
        else:
            print("⚠️ WordProcessor not initialized for this session")
        
        # Continue dengan processing ayah-level (untuk backward compatibility)
        # Tapi tidak perlu kirim progress lagi karena sudah kirim word_feedback

        # Load verses once
        if not session["verses"]:
            session["verses"] = await text_aligner.get_surah_verses(session["surah"]) or []

        # 🎯 WINDOWED SEARCH: Search only in window around expected ayah to prevent far jumps
        expected = session.get("expected_ayah", 1)
        window_size = session.get("window_size", 5)
        min_confidence = session.get("dynamic_min_confidence", session.get("min_confidence", 0.45))
        if session.get("miss_streak", 0) >= 2:
            window_size = max(2, window_size - 1)
        
        # 🔄 DYNAMIC WINDOW: Jika user loncat jauh (>10 ayat), handle secara smart
        last_ayah = session.get("current_ayah", expected)
        jump_distance = abs(expected - last_ayah) if last_ayah else 0
        
        if jump_distance > 10:
            # User loncat jauh (sengaja skip banyak ayat)
            # Option 1: Expand window untuk cover lompatan
            window_size = min(20, jump_distance + 5)  # Expand up to 20 ayahs
            print(f"🚀 Far jump detected ({jump_distance} ayahs), expanding window to ±{window_size}")
            
            # Option 2: Auto-adjust expected ayah jika confidence tinggi
            # Akan dihandle setelah deteksi best_ayah
        
        # Define search window
        search_start = max(1, expected - window_size)
        search_end = min(len(session["verses"]), expected + window_size)
        
        print(f"🔍 Searching for ayah in window [{search_start} - {search_end}], expected: {expected}")
        
        # Find best matching ayah WITHIN THE WINDOW
        best_score = -1.0
        best_ayah = expected  # Default to expected if no good match
        best_words = []
        best_ref = ""
        expected_score = None
        expected_words = []
        
        for v in session["verses"]:
            ayah_num = int(v.get("number", 0))
            
            # 🔒 SKIP ayahs outside the search window
            if ayah_num < search_start or ayah_num > search_end:
                continue
                
            ref_text = v.get("text", "")
            score = text_aligner.calculate_similarity(transcription, ref_text)
            
            print(f"  Ayah {ayah_num}: similarity = {score:.2f}")
            
            # Track expected ayah score for tie-breaking
            if ayah_num == expected:
                expected_score = score
                expected_words = text_aligner.align_words(transcription, ref_text)["words"]
            
            if score > best_score:
                best_score = score
                best_ayah = ayah_num
                best_ref = ref_text
                best_words = text_aligner.align_words(transcription, ref_text)["words"]
        
        # 🤝 TIE-BREAK: Prefer expected ayah when scores are close
        tie_margin = session.get("tie_margin", 0.07)  # 7% default margin
        if (
            best_ayah != expected and
            expected_score is not None and
            (best_score - expected_score) <= tie_margin
        ):
            print(f"🤝 Tie-break applied: preferring expected ayah {expected} (best={best_score:.2f}, expected={expected_score:.2f}, Δ={(best_score - expected_score):.2f})")
            best_ayah = expected
            best_score = expected_score
            best_words = expected_words
        
        max_leap = session.get("max_leap", 2)  # LOWERED: Only allow 1 ayah jump without high confidence
        base_leap_conf = session.get("leap_confidence")
        leap_confidence = max(base_leap_conf if base_leap_conf is not None else min_confidence + 0.25, min_confidence + 0.05)  # INCREASED: Need higher confidence to jump
        leap_delta = session.get("leap_delta", 0.08)
        max_backtrack = session.get("max_backtrack", 1)
        base_back_conf = session.get("backtrack_confidence")
        backtrack_confidence = max(base_back_conf if base_back_conf is not None else min_confidence + 0.1, min_confidence + 0.05)

        jump = abs(best_ayah - expected)

        if best_ayah > expected and jump > max_leap:
            score_gap = best_score - (expected_score or 0.0)
            if best_score < leap_confidence or score_gap < leap_delta:
                print(
                    f"Jump {jump} ayahs ignored (score={best_score:.2f}, gap={score_gap:.2f}, expected={expected_score or 0.0:.2f})"
                )
                session.setdefault("rejection_log", []).append({**diagnostics, "rejected_reason": "leap_blocked", "score": best_score, "gap": score_gap, "target": best_ayah})
                session["rejection_log"] = session["rejection_log"][-10:]
                consume_buffer(max(1, min(slice_end // 3, int(sample_rate * 0.8))))
                return

        if best_ayah < expected - max_backtrack:
            if best_score < backtrack_confidence:
                print(
                    f"Backtrack to ayah {best_ayah} ignored (score={best_score:.2f}, needed ≥{backtrack_confidence:.2f})"
                )
                session.setdefault("rejection_log", []).append({**diagnostics, "rejected_reason": "backtrack_blocked", "score": best_score, "target": best_ayah})
                session["rejection_log"] = session["rejection_log"][-10:]
                consume_buffer(max(1, min(slice_end // 3, int(sample_rate * 0.8))))
                return

        # ⚠️ CONFIDENCE CHECK with FALLBACK
        strong_confidence = best_score >= (min_confidence + 0.08)
        moderate_confidence = best_score >= min_confidence

        if not moderate_confidence:
            if best_score >= 0.25:
                print(f"Low confidence ({best_score:.2f}), but accepting (fallback mode)")
            else:
                session.setdefault("rejection_log", []).append({**diagnostics, "rejected_reason": "low_similarity", "score": best_score})
                session["rejection_log"] = session["rejection_log"][-10:]
                print(f"Very low confidence ({best_score:.2f}), ignoring transcription")
                consume_buffer(max(1, min(slice_end // 2, int(sample_rate * 1.2))))
                return
        else:
            print(f"Best match: Ayah {best_ayah} with score {best_score:.2f}")

        acc = text_aligner.calculate_accuracy(best_words)
        matched_pct = acc.get("matched", 0.0)
        
        # 🛡️ CONFIRMATION BUFFER: Require multiple detections to prevent false jumps
        confirmation_buffer = session.get("confirmation_buffer", {})
        confirmation_threshold = session.get("confirmation_threshold", 1)
        
        # Increment confirmation count for detected ayah
        if best_ayah not in confirmation_buffer:
            confirmation_buffer[best_ayah] = 0
        confirmation_buffer[best_ayah] += 1
        
        # Reset other ayahs in buffer (user moved on)
        for ayah in list(confirmation_buffer.keys()):
            if ayah != best_ayah:
                confirmation_buffer[ayah] = max(0, confirmation_buffer[ayah] - 1)
                if confirmation_buffer[ayah] == 0:
                    del confirmation_buffer[ayah]
        
        session["confirmation_buffer"] = confirmation_buffer
        
        # 🔒 ONLY UPDATE if confirmed OR if it's the expected ayah
        is_expected = best_ayah == expected
        fallback_flag = not moderate_confidence
        leap_margin = session.get("leap_margin", 0.06)

        required_count = confirmation_threshold
        if is_expected:
            required_count = max(1, confirmation_threshold - 1)
        if jump > 1 and not strong_confidence:
            required_count += 1
        if best_ayah != expected and (strong_confidence or (expected_score is not None and (best_score - expected_score) >= leap_margin)):
            required_count = 1

        is_confirmed = confirmation_buffer[best_ayah] >= required_count or (best_ayah != expected and strong_confidence)

        if not (is_confirmed or is_expected):
            pending_latest = session.setdefault("pending_cooldown", {})
            pending_latest[best_ayah] = time.time()
            session["pending_cooldown"] = pending_latest
            print(f"Ayah {best_ayah} pending confirmation ({confirmation_buffer[best_ayah]}/{required_count})")
            consume_buffer(max(1, min(slice_end // 4, int(sample_rate * 0.6))))
            return
        
        pending = session.get("alignment_pending")
        patience = session.get("alignment_patience", 3)
        delta = session.get("alignment_delta", 0.05)

        pending_latest = session.get("pending_cooldown", {})
        cooldown_wait = session.get("cooldown_window", 1.8)

        allow_emit = True
        if best_ayah != expected:
            session["alignment_pending"] = None
        else:
            if pending and pending.get("ayah") == best_ayah:
                improvement = best_score - pending.get("best_score", 0.0)
                warmup_attempts = pending.get("warmup_attempts", 0)
                max_warmup_attempts = session.get("max_warmup_attempts", 5)  # ✅ NEW
                
                # ✅ FIX: Force emit after max attempts
                if warmup_attempts >= max_warmup_attempts:
                    print(f"✅ Warm-up complete after {warmup_attempts} attempts (score {best_score:.2f}) - forcing emit")
                    session["alignment_pending"] = None
                    allow_emit = True
                elif improvement < delta and pending.get("count", 1) < patience and best_score < (min_confidence + delta):
                    pending["count"] = pending.get("count", 1) + 1
                    pending["best_score"] = max(pending.get("best_score", 0.0), best_score)
                    pending["warmup_attempts"] = warmup_attempts + 1  # ✅ NEW
                    session["alignment_pending"] = pending
                    print(f"Alignment pending for ayah {best_ayah} (Δ={improvement:.3f}, {pending['count']}/{patience}, attempts={warmup_attempts + 1}/{max_warmup_attempts})")
                    consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                    return
                else:
                    pending["best_score"] = max(pending.get("best_score", 0.0), best_score)
                    session["alignment_pending"] = None
            else:
                max_warmup_attempts = session.get("max_warmup_attempts", 5)  # ✅ NEW
                session["alignment_pending"] = {"ayah": best_ayah, "best_score": best_score, "count": 1, "warmup_attempts": 1}
                if best_score < min_confidence:  # ✅ FIX: Only if very low
                    print(f"⏳ Alignment warm-up for ayah {best_ayah} (score {best_score:.2f}, attempt 1/{max_warmup_attempts})")
                    consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                    allow_emit = False
                else:
                    print(f"✅ Score acceptable ({best_score:.2f}), skipping warm-up")
                    session["alignment_pending"] = None
        if allow_emit:
            last_time = pending_latest.get(best_ayah)
            now = time.time()
            if last_time is not None and (now - last_time) < cooldown_wait:
                wait_left = max(0.0, cooldown_wait - (now - last_time))
                print(f"⏳ Cooldown: holding ayah {best_ayah} for {wait_left:.1f}s grace window")
                consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                return

        print(f"✅ Ayah {best_ayah} CONFIRMED (count: {confirmation_buffer[best_ayah]})")
        
        # 🚨 STUCK DETECTION: Jika terus detect ayat yang sama padahal expected berbeda
        if best_ayah != expected:
            if session.get("last_detected_ayah") == best_ayah:
                session["stuck_count"] = session.get("stuck_count", 0) + 1
                print(f"⚠️ Stuck detection: Same ayah {best_ayah} detected {session['stuck_count']} times (expected: {expected})")
                
                if session["stuck_count"] >= session.get("stuck_threshold", 1):
                    print(f"🔄 STUCK! Resetting expected_ayah to {best_ayah + 1}")
                    session["expected_ayah"] = best_ayah + 1
                    session["stuck_count"] = 0
            else:
                session["stuck_count"] = 0
        else:
            session["stuck_count"] = 0
        
        session["last_detected_ayah"] = best_ayah

        # 🎨 FIX: Live update - ALWAYS set status (no gray zone!)
        # Always update status even if already exists (for re-evaluation)
        if matched_pct >= 55.0:  # Use min_confidence threshold
            session["verse_status"][best_ayah] = "matched"  # HIJAU: Bacaan benar (≥55%)
            print(f"🎨 verse_status[{best_ayah}] = MATCHED ({matched_pct:.1f}%)")
        else:
            session["verse_status"][best_ayah] = "mismatched"  # MERAH: Bacaan salah (<55%)
            print(f"🎨 verse_status[{best_ayah}] = MISMATCHED ({matched_pct:.1f}%)")
        
        # 💾 Save state to Redis (active)
        save_session_to_redis("active")
        # ✅ NO GRAY ZONE: Always set status for all ayahs!
        # ✅ NO CHECK: Always update even if exists!

        session["current_ayah"] = best_ayah
        session["last_alignment"] = best_words
        session["alignment_history"] = (session.get("alignment_history", []) + [{"ayah": best_ayah, "score": best_score}])[-5:]
        if best_ayah == expected:
            session["alignment_pending"] = {"ayah": best_ayah, "best_score": best_score, "count": session.get("alignment_patience", 3)}
        else:
            session["alignment_pending"] = None

        # 🎯 TARTIB EVALUATION: Evaluate sequence order (always allow skips forward)
        tartib_result = evaluate_tartib(best_ayah, allow_skip=True)
        
        # 📖 NEW: Tajweed Analysis (if enabled)
        tajweed_result = None
        makharij_result = None
        if session.get("enable_tajweed_analysis", True):
            if TAJWEED_AVAILABLE and tajweed_analyzer:
                try:
                    tajweed_result = tajweed_analyzer.analyze_tajweed(
                        enhanced_audio if AUDIO_QUALITY_AVAILABLE else audio_chunk,
                        transcription,
                        best_ref,
                        sample_rate
                    )
                    print(f"📖 Tajweed score: {tajweed_result.get('overall_tajweed_score', 0):.1f}/100")
                except Exception as e:
                    print(f"⚠️ Tajweed analysis failed: {e}")
            
            if TAJWEED_AVAILABLE and makharij_analyzer:
                try:
                    makharij_result = makharij_analyzer.analyze_makharij(
                        enhanced_audio if AUDIO_QUALITY_AVAILABLE else audio_chunk,
                        transcription,
                        sample_rate
                    )
                    print(f"🗣️ Makharij accuracy: {makharij_result.get('accuracy_percentage', 0):.1f}%")
                except Exception as e:
                    print(f"⚠️ Makharij analysis failed: {e}")

        progress_payload = {
            "type": "progress",
            "ayah": best_ayah,
            "words": best_words,
            "transcription": transcription,
            "verse_status_map": session.get("verse_status", {}),
            "tartib_status": tartib_result["tartib_status"],
            "expected_ayah": tartib_result["expected_ayah"],
        }
        
        # Add Tajweed results if available (convert numpy types to Python native)
        if tajweed_result:
            progress_payload["tajweed"] = {
                k: float(v) if hasattr(v, 'item') else v
                for k, v in tajweed_result.items()
            }
        if makharij_result:
            progress_payload["makharij"] = {
                k: float(v) if hasattr(v, 'item') else v
                for k, v in makharij_result.items()
            }
        if audio_quality_result:
            progress_payload["audio_quality"] = {
                "snr_db": float(audio_quality_result["snr_db"]),
                "volume_db": float(audio_quality_result["volume_db"]),
                "clarity_score": float(audio_quality_result["clarity_score"]),
                "optimal": bool(audio_quality_result["optimal_for_recognition"])
            }

        queue = session.setdefault("pending_queue", [])
        now = time.time()
        processing_delay = session.get("processing_delay", 0.0)
        cooldown_map = session.setdefault("pending_cooldown", {})
        cooldown_map[best_ayah] = now

        existing_entry = None
        for item in queue:
            if item.get("ayah") == best_ayah:
                existing_entry = item
                break

        if existing_entry:
            existing_entry.update({
                "payload": progress_payload,
                "last_update": now,
                "delay_until": now + processing_delay,
            })
        else:
            if queue and queue[-1].get("ayah") != best_ayah:
                print(f"🧺 Queuing ayah {best_ayah} while previous ayahs await emission")
            queue.append({
                "ayah": best_ayah,
                "payload": progress_payload,
                "timestamp": now,
                "last_update": now,
                "delay_until": now + processing_delay,
            })
            limit = session.get("pending_queue_limit", 6)
            if len(queue) > limit:
                dropped = queue.pop(0)
                session.setdefault("pending_cooldown", {}).pop(dropped.get("ayah"), None)
                print(f"⚖️ Dropping oldest pending ayah {dropped.get('ayah')} to keep queue ≤ {limit}")

        session["pending_queue"] = queue

        overlap_keep = int(sample_rate * session.get("success_overlap", 0.5))
        overlap_keep = min(overlap_keep, slice_end // 2)
        consume_buffer(max(1, slice_end - overlap_keep))

    try:
        while True:
            raw = await websocket.receive_text()
            message = json.loads(raw)
            mtype = message.get("type")

            if mtype == "start":
                try:
                    # 🔐 Extract user info from message (if provided by frontend)
                    print(f"📥 START message keys: {list(message.keys())}")
                    
                    if "user_uuid" in message:
                        session["user_uuid"] = message.get("user_uuid")
                        session["user_email"] = message.get("user_email", "")
                        print(f"🔐 Authenticated user: {session['user_email']} ({session['user_uuid']})")
                    else:
                        print(f"⚠️ Anonymous session (no user_uuid in message)")
                    
                    # 🔄 CHECK FOR RESUME
                    resume_session_id = message.get("resume_session_id")
                    
                    if resume_session_id:
                        # ✅ RESUME MODE: Try Redis first, then Database
                        print(f"📂 Attempting to resume session: {resume_session_id}")
                        
                        # 1. Try Redis
                        saved_session = redis_client.get_session(resume_session_id)
                        source = "Redis"
                        
                        # 2. Fallback to Supabase
                        if not saved_session:
                            print(f"⚠️ Session not found in Redis, checking Supabase...")
                            saved_session = await load_session_from_db(resume_session_id)
                            source = "Supabase"
                        
                        if saved_session:
                            # Restore session state
                            session["surah"] = saved_session.get("surah_id") or saved_session.get("surah")
                            session["current_ayah"] = saved_session.get("ayah") or saved_session.get("current_ayah")
                            
                            # ✅ Get position from message (frontend) or saved session
                            resume_position = message.get("position")
                            saved_position = saved_session.get("position", 0)
                            session["position"] = resume_position if resume_position is not None else saved_position
                            
                            # Restore progress data
                            session_data = saved_session.get("data", {})
                            session["verse_status"] = session_data.get("verse_status", {}) or saved_session.get("verse_status", {})
                            session["word_status_map"] = session_data.get("word_status_map", {}) or saved_session.get("word_status_map", {})  # ✅ NEW
                            session["tartib_status"] = session_data.get("tartib_status", {}) or saved_session.get("tartib_status", {})
                            
                            # If expected_ayah not in saved data, infer it
                            session["expected_ayah"] = saved_session.get("expected_ayah") or session["current_ayah"]
                            
                            # Ensure session_id matches
                            session["session_id"] = resume_session_id
                            
                            print(f"✅ Session RESUMED from {source}: Surah {session['surah']}, Ayah {session['current_ayah']}, Position {session['position']}")
                            print(f"   📊 Restored {len(session['verse_status'])} verse statuses")
                            print(f"   🎨 Restored word colors for {len(session['word_status_map'])} ayahs")  # ✅ NEW
                            
                            # Load verses
                            session["verses"] = await text_aligner.get_surah_verses(session["surah"]) or []
                            
                            # ✅ Initialize word processor from resumed position
                            word_proc = WordProcessor(text_aligner)
                            await word_proc.load_ayah_words(session["surah"], session["current_ayah"])
                            
                            # ✅ CRITICAL: Set word position to resume from exact word
                            if session["position"] > 0:
                                word_proc.current_word_index = session["position"]
                                print(f"   ⏩ Word processor starting from word index {session['position']} (word #{session['position'] + 1})")
                            else:
                                word_proc.current_word_index = 0
                                print(f"   📍 Word processor starting from beginning of ayah")
                            
                            word_processor_instances[session["session_id"]] = word_proc
                            
                            # Save active state to Redis immediately to refresh TTL
                            save_session_to_redis("active")
                            
                            # Send resume confirmation - get word results from Redis
                            word_results = redis_session_manager.get_word_results(session["session_id"])
                            
                            # ✅ Convert word_results list to word_status_map dict for Flutter
                            # Flutter expects: {ayah: {word_index: status}}
                            word_status_map_for_flutter = {}
                            for wr in word_results:
                                ayah = str(wr["ayah"])
                                word = str(wr["word"])
                                status = wr["status"]
                                
                                if ayah not in word_status_map_for_flutter:
                                    word_status_map_for_flutter[ayah] = {}
                                word_status_map_for_flutter[ayah][word] = status
                            
                            print(f"📤 Sending resumed event with {len(word_status_map_for_flutter)} ayahs colored")
                            
                            await websocket.send_json({
                                "type": "resumed",
                                "message": f"Resumed from Surah {session['surah']}, Ayah {session['current_ayah']}, Word {session['position'] + 1}",
                                "surah": session["surah"],
                                "ayah": session["current_ayah"],
                                "position": session["position"],
                                "word_results": word_results,  # List format (for backward compat)
                                "word_status_map": word_status_map_for_flutter,  # ✅ Map format for Flutter (SEMUA ayat)
                                "verse_status_map": session.get("verse_status", {}),  # ✅ NEW: Verse colors (hijau/merah per ayah)
                                "tartib_status": session["tartib_status"],
                                "expected_ayah": session["expected_ayah"],
                                "session_id": session["session_id"]
                            })
                            
                            # Skip rest of start logic (already resumed)
                            continue
                        else:
                            print(f"⚠️ Session {resume_session_id} not found or not paused, starting fresh")
                    
                    # 🆕 NEW SESSION MODE: Parse location with setoran support
                    location = None
                    setoran_mode = message.get("setoran", "surat")  # Default: surat
                    setoran_ke = message.get("ke")  # Which surah/juz/page
                    
                    # ✅ MODE 1: Setoran mode (surat/juz/halaman)
                    if setoran_mode and setoran_ke:
                        print(f"🎯 Setoran mode detected: {setoran_mode} ke-{setoran_ke}")
                        
                        # Validate setoran parameters
                        is_valid, error_msg = setoran_helper.validate_setoran(setoran_mode, setoran_ke)
                        if not is_valid:
                            await websocket.send_json({
                                "type": "error",
                                "message": error_msg
                            })
                            continue
                        
                        # Convert to location
                        location = await setoran_helper.get_location(
                            setoran_mode=setoran_mode,
                            ke=setoran_ke,
                            start_ayah=message.get("ayah", message.get("starting_ayah")),
                            start_word=message.get("word", message.get("position"))
                        )
                        
                        if not location:
                            await websocket.send_json({
                                "type": "error",
                                "message": f"Failed to get location for {setoran_mode} {setoran_ke}"
                            })
                            continue
                        
                        print(f"✅ Setoran converted: {setoran_mode} ke-{setoran_ke} → {location}")
                        print(f"   Description: {location.get_setoran_description()}")
                    
                    # MODE 2: Direct location format (surah:ayah:word) - backward compatible
                    elif "location" in message:
                        location = LocationParser.parse(message["location"])
                        if not location:
                            await websocket.send_json({
                                "type": "error",
                                "message": f"Invalid location format: {message['location']}"
                            })
                            continue
                        print(f"🎯 Parsed location: {location}")
                    
                    # MODE 3a: Page-based navigation
                    elif "page" in message:
                        page_num = message.get("page")
                        ayah_val = message.get("ayah")
                        word_val = message.get("word", message.get("position", 0))
                        print(f"📄 Page-based navigation: page={page_num}, ayah={ayah_val}, word={word_val}")
                        
                        # Convert page to location
                        location = await page_location_helper.get_location(
                            page=page_num,
                            ayah=ayah_val,
                            word=word_val
                        )
                        if location:
                            print(f"🎯 Page {page_num} → {location}")
                    
                    # MODE 3b: Juz-based navigation  
                    elif "juz" in message:
                        juz_num = message.get("juz")
                        ayah_val = message.get("ayah")
                        word_val = message.get("word", message.get("position", 0))
                        print(f"📚 Juz-based navigation: juz={juz_num}, ayah={ayah_val}, word={word_val}")
                        
                        # Convert juz to location
                        location = await juz_location_helper.get_location(
                            juz=juz_num,
                            ayah=ayah_val,
                            word=word_val
                        )
                        if location:
                            print(f"🎯 Juz {juz_num} → {location}")
                    
                    # MODE 3c: Separate fields (surah/ayah/word) - backward compatible
                    elif "surah" in message or "ayah" in message or "word" in message:
                        # ✅ DEBUG: Print what we're trying to parse
                        surah_val = message.get("surah")
                        ayah_val = message.get("ayah", message.get("starting_ayah"))
                        word_val = message.get("word", message.get("position", 0))
                        print(f"🔍 Parsing components: surah={surah_val}, ayah={ayah_val}, word={word_val}")
                        
                        location = LocationParser.parse({
                            "surah": surah_val,
                            "ayah": ayah_val,
                            "word": word_val
                        })
                        if location:
                            print(f"🎯 Parsed from components: {location}")
                        else:
                            print(f"❌ LocationParser.parse() returned None")
                    
                    # ✅ REQUIRED: Frontend must provide location (surah/page/juz)
                    if not location:
                        await websocket.send_json({
                            "type": "error",
                            "message": "Location required: Please provide surah, page, or juz number"
                        })
                        print("❌ No location provided - start command rejected")
                        break
                    
                    # Set session from location
                    session["surah"] = location.surah
                    session["current_ayah"] = location.ayah
                    session["word"] = location.word
                    session["position"] = location.word  # Keep both for compatibility
                    
                    # ✅ Save setoran metadata
                    if location.setoran_mode:
                        session["setoran_mode"] = location.setoran_mode
                        session["setoran_ke"] = location.setoran_ke
                        print(f"📍 Starting at location: {location} ({location.get_setoran_description()})")
                    else:
                        session["setoran_mode"] = "surat"  # Default
                        session["setoran_ke"] = location.surah
                        print(f"📍 Starting at location: {location}")
                    
                    print(f"   Surah {location.surah}, Ayah {location.ayah}, Word {location.word}")
                    
                    session["audio_buffer"] = []
                    
                    print(f"📖 Loading verses for Surah {session['surah']}...")
                    session["verses"] = await text_aligner.get_surah_verses(session["surah"]) or []
                    
                    if not session["verses"]:
                        print(f"⚠️ WARNING: No verses loaded for Surah {session['surah']}!")
                        await websocket.send_json({
                            "type": "error",
                            "message": f"Failed to load Surah {session['surah']} data. Please check database connection."
                        })
                        continue
                    
                    print(f"✅ Loaded {len(session['verses'])} verses for Surah {session['surah']}")
                    
                    # 📝 Initialize word processor for per-word processing
                    print(f"📝 Initializing word processor...")
                    word_proc = WordProcessor(text_aligner)
                    await word_proc.load_ayah_words(session["surah"], location.ayah)
                    
                    # ✅ NEW: Set starting word position (1-based)
                    if location.word > 0:
                        # Database uses 1-based indexing, WordProcessor uses 0-based internally
                        word_proc.current_word_index = location.word - 1
                        print(f"   ⏩ Starting from word {location.word} (index {word_proc.current_word_index})")
                        print(f"   ⏭️  Skipping first {location.word - 1} words")
                    else:
                        word_proc.current_word_index = 0
                        print(f"   📍 Starting from beginning of ayah")
                    
                    word_processor_instances[session["session_id"]] = word_proc
                    print(f"✅ [WordProcessor] Initialized for session {session['session_id']} at {location}")
                    
                except Exception as e:
                    print(f"❌ ERROR during start: {e}")
                    import traceback
                    traceback.print_exc()
                    await websocket.send_json({
                        "type": "error",
                        "message": f"Failed to initialize: {str(e)}"
                    })
                    continue
                
                # 🎯 TARTIB: Reset tartib evaluation state
                session["tartib_status"] = {}
                # ✅ FIX: Use starting ayah (not always 1)
                session["expected_ayah"] = session["current_ayah"]
                session["verse_status"] = {}
                session["confirmation_buffer"] = {}
                session["miss_streak"] = 0
                session["silence_streak"] = 0
                session["rejection_log"] = []
                session["alignment_pending"] = None
                session["alignment_history"] = []
                session["pending_queue"] = []
                session["pending_cooldown"] = {}
                session["silence_since"] = None
                
                # 🎯 CONFIG: Allow client to configure search parameters
                session["window_size"] = int(message.get("window_size", 5))
                session["min_confidence"] = float(message.get("min_confidence", 0.35))  # LOWERED: 35% (easier to match)
                session["confirmation_threshold"] = int(message.get("confirmation_threshold", 1))  # 3 for stability
                session["tie_margin"] = float(message.get("tie_margin", 0.05))  # 5% prefer expected ayah
                session["processing_delay"] = float(message.get("processing_delay", 0.0))  # ✅ FIX: No delay - instant feedback
                session["stuck_threshold"] = int(message.get("stuck_threshold", 2))  # Max stuck before reset
                session["queue_min_duration"] = float(message.get("queue_min_duration", 0.8))
                session["max_buffer_duration"] = float(message.get("max_buffer_duration", 4.5))
                session["max_chunk_duration"] = float(message.get("max_chunk_duration", 3.0))
                session["alignment_patience"] = int(message.get("alignment_patience", 3))
                session["alignment_delta"] = float(message.get("alignment_delta", 0.05))
                session["leap_margin"] = float(message.get("leap_margin", 0.06))
                session["success_overlap"] = float(message.get("success_overlap", 0.5))
                session["max_leap"] = int(message.get("max_leap", 5))  # LOWERED: Only 1 ayah jump
                session["max_backtrack"] = int(message.get("max_backtrack", 1))
                session["leap_confidence"] = float(message.get("leap_confidence", session["min_confidence"] + 0.25))  # INCREASED: Need higher confidence
                session["leap_delta"] = float(message.get("leap_delta", 0.08))
                session["backtrack_confidence"] = float(message.get("backtrack_confidence", session["min_confidence"] + 0.1))
                session["cooldown_window"] = float(message.get("cooldown_window", 2.5))
                session["hold_duration"] = float(message.get("hold_duration", 0.0))  # ✅ FIX: No hold - instant emit
                session["base_min_confidence"] = session["min_confidence"]
                session["dynamic_min_confidence"] = session["min_confidence"]
                session["buffer_duration"] = 0.0
                
                # 🎙️ NEW: Audio quality and Tajweed configuration
                session["enable_audio_enhancement"] = bool(message.get("enable_audio_enhancement", True))
                session["enable_tajweed_analysis"] = bool(message.get("enable_tajweed_analysis", True))
                session["enable_makharij_analysis"] = bool(message.get("enable_makharij_analysis", True))
                session["audio_quality_alerts"] = bool(message.get("audio_quality_alerts", True))
                
                print(f"🎆 New tartib session for Surah {session['surah']}")
                print(f"  🔍 Window: ±{session['window_size']} ayahs")
                print(f"  🎯 Min confidence: {session['min_confidence']*100}%")
                print(f"  🛡️ Confirmation: {session['confirmation_threshold']} detections")
                print(f"  🤝 Tie margin: {session['tie_margin']*100}% (prefer expected)")
                print(f"  🚨 Stuck threshold: {session['stuck_threshold']} times")
                print(f"  ⏳ Processing delay: {session['processing_delay']}s (untuk UX natural)")
                print(f"  🎚️ Queue min duration: {session['queue_min_duration']}s")
                print(f"  🎚️ Max buffer duration: {session['max_buffer_duration']}s")
                print(f"  🎚️ Max chunk duration: {session['max_chunk_duration']}s")
                print(f"  🔁 Alignment patience: {session['alignment_patience']} chunks")
                print(f"  🪜 Leap margin: {session['leap_margin']*100:.1f}%")
                print(f"  🔄 Success overlap retained: {session['success_overlap']}s")
                print(f"  🚀 Max leap without strong confidence: {session['max_leap']} ayahs")
                print(f"  ↩️ Max backtrack without strong confidence: {session['max_backtrack']} ayahs")
                print(f"  🕒 Cooldown window: {session['cooldown_window']}s before finalizing ayah")
                print(f"  🔇 Hold duration: {session['hold_duration']}s of silence before emit")
                if AUDIO_QUALITY_AVAILABLE:
                    print(f"  🎙️ Audio enhancement: {'enabled' if session['enable_audio_enhancement'] else 'disabled'}")
                if TAJWEED_AVAILABLE:
                    print(f"  📖 Tajweed analysis: {'enabled' if session['enable_tajweed_analysis'] else 'disabled'}")
                    print(f"  🗣️ Makharij analysis: {'enabled' if session['enable_makharij_analysis'] else 'disabled'}")
                
                # 💾 Create session in Redis using RedisSessionManager
                current_location = Location.from_components(
                    session["surah"],
                    session["current_ayah"],
                    session.get("word", 0),
                    setoran_mode=session.get("setoran_mode"),
                    setoran_ke=session.get("setoran_ke")
                )
                
                redis_session_manager.create_session(
                    session_id=session["session_id"],
                    user_id=session.get("user_uuid") or session.get("user_id", "anonymous"),  # ✅ Use UUID
                    location=str(current_location),
                    setoran=session.get("setoran_mode", "surat"),
                    ke=str(session.get("setoran_ke", session["surah"]))
                )
                
                save_session_to_redis("active")
                
                # Build location string
                current_location = Location.from_components(
                    session["surah"],
                    session["current_ayah"],
                    session.get("word", 0)
                )
                
                await websocket.send_json({
                    "type": "started",
                    "location": str(current_location),  # ✅ NEW: Location format surah:ayah:word
                    "surah": session["surah"],
                    "ayah": session["current_ayah"],
                    "word": session.get("word", 0),
                    "message": f"Recording started at {current_location}",
                    "expected_ayah": session["current_ayah"],  # ✅ FIX: Send actual starting ayah
                    "session_id": session["session_id"],  # ✅ Send session ID for recovery
                    "features": {
                        "audio_quality_available": AUDIO_QUALITY_AVAILABLE,
                        "tajweed_available": TAJWEED_AVAILABLE,
                        "audio_enhancement": session["enable_audio_enhancement"],
                        "tajweed_analysis": session["enable_tajweed_analysis"],
                        "makharij_analysis": session["enable_makharij_analysis"]
                    },
                    "config": {
                        "window_size": session["window_size"],
                        "min_confidence": session["min_confidence"],
                        "confirmation_threshold": session["confirmation_threshold"],
                        "processing_delay": session["processing_delay"],
                        "queue_min_duration": session["queue_min_duration"],
                        "max_buffer_duration": session["max_buffer_duration"],
                        "max_chunk_duration": session["max_chunk_duration"],
                        "alignment_delta": session["alignment_delta"],
                        "alignment_patience": session["alignment_patience"],
                        "leap_margin": session["leap_margin"],
                        "success_overlap": session["success_overlap"],
                        "max_leap": session["max_leap"],
                        "max_backtrack": session["max_backtrack"],
                        "leap_confidence": session["leap_confidence"],
                        "leap_delta": session["leap_delta"],
                        "backtrack_confidence": session["backtrack_confidence"],
                        "cooldown_window": session["cooldown_window"],
                        "hold_duration": session["hold_duration"],
                    }
                })

            elif mtype == "audio":
                b64 = message.get("data")
                if not b64:
                    continue
                
                try:
                    audio_bytes = base64.b64decode(b64)
                    
                    # ✅ Validate buffer size (must be multiple of 2 for int16)
                    if len(audio_bytes) == 0:
                        print(f"⚠️ Empty audio chunk received, skipping")
                        continue
                    
                    if len(audio_bytes) % 2 != 0:
                        # Pad with one zero byte to make it even
                        audio_bytes += b'\x00'
                        print(f"⚠️ Audio buffer padded: {len(audio_bytes)} bytes (was odd)")
                    
                    audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
                    audio_float = (audio_array.astype(np.float32) / 32768.0).tolist()
                    session["audio_buffer"].extend(audio_float)
                except Exception as e:
                    print(f"❌ Error decoding audio chunk: {e}")
                    print(f"   Base64 length: {len(b64) if b64 else 0}")
                    print(f"   Audio bytes length: {len(audio_bytes) if 'audio_bytes' in locals() else 'N/A'}")
                    continue
                max_buffer_samples = int(sample_rate * session.get("max_buffer_duration", 4.5))
                if len(session["audio_buffer"]) > max_buffer_samples:
                    session["audio_buffer"] = session["audio_buffer"][-max_buffer_samples:]
                session["buffer_duration"] = len(session["audio_buffer"]) / sample_rate
                
                # 🚀 CONTINUOUS REAL-TIME PROCESSING: Process setiap audio chunk masuk
                # Tidak menunggu stop recording, langsung process dan kirim feedback
                await process_buffer_and_emit_progress()

            elif mtype == "pause":
                # ⏸️ PAUSE: User temporary stop, bisa resume nanti
                print(f"⏸️ Session PAUSED by user")
                
                # ✅ Get current word position
                word_proc = word_processor_instances.get(session["session_id"])
                current_position = word_proc.current_word_index if word_proc else 0
                
                # 💾 Save state to Redis (paused)
                save_session_to_redis("paused")
                
                # Process pending queue
                pending_queue = session.get("pending_queue", [])
                while pending_queue:
                    entry = pending_queue.pop(0)
                    delay_until = entry.get("delay_until")
                    if delay_until:
                        await asyncio.sleep(max(0.0, delay_until - time.time()))
                    await websocket.send_json(entry["payload"])
                session["pending_queue"] = []
                session.setdefault("pending_cooldown", {}).clear()
                session["silence_since"] = None

                # Compute accuracy from last alignment
                acc = text_aligner.calculate_accuracy(session.get("last_alignment", []))
                ayah_number = session.get("current_ayah", 1)
                
                # Determine ayah status
                status = "matched" if acc.get("matched", 0.0) >= 55.0 else "mismatched"
                session["verse_status"][ayah_number] = status

                # Tartib statistics
                tartib_stats = {
                    "correct": sum(1 for s in session["tartib_status"].values() if s == "correct"),
                    "skipped": sum(1 for s in session["tartib_status"].values() if s == "skipped"),
                    "total": len(session["tartib_status"])
                }
                
                # Save to Supabase with status "paused"
                # Get word results from Redis to save to database
                word_results_for_db = {}
                surah_id = session.get("surah")
                word_results = redis_session_manager.get_word_results(session["session_id"], surah=surah_id)
                for word_data in word_results:
                    ayah_key = word_data["ayah"]
                    word_idx = word_data["word"]
                    if ayah_key not in word_results_for_db:
                        word_results_for_db[ayah_key] = {}
                    word_results_for_db[ayah_key][word_idx] = word_data["status"]
                
                try:
                    surah_id = session.get("surah")
                    if surah_id:  # ✅ Only save if surah is set
                        user_uuid = session.get("user_uuid")
                        user_email = session.get("user_email")
                        print(f"💾 Saving PAUSED session:")
                        print(f"   Session ID: {session.get('session_id')}")
                        print(f"   User UUID: {user_uuid}")
                        print(f"   User Email: {user_email}")
                        print(f"   Surah: {surah_id}, Ayah: {ayah_number}, Position: {current_position}")
                        
                        await supabase_client.save_session(
                            session_id=session.get("session_id", str(int(time.time()))),
                            user_id=session.get("user_id", "anonymous"),
                            surah_id=surah_id,
                            ayah=ayah_number,
                            position=current_position,
                            matched=acc.get("matched", 0.0),
                            errors=acc.get("errors", 0.0),
                            skipped=acc.get("skipped", 0.0),
                            word_status_map=word_results_for_db,
                            tartib_status=session.get("tartib_status", {}),
                            tartib_stats=tartib_stats,
                            user_uuid=user_uuid,
                            user_email=user_email,
                            status="paused"
                        )
                        print(f"✅ Session saved to Supabase with status PAUSED")
                    else:
                        print("⚠️ Cannot save session: No surah set")
                except Exception as e:
                    print(f"⚠️ Failed to save paused session: {e}")

                # Send paused confirmation - get word results from Redis
                surah_id = session.get("surah")
                word_results = redis_session_manager.get_word_results(session["session_id"], surah=surah_id)
                accuracy = redis_session_manager.get_accuracy(session["session_id"])
                
                await websocket.send_json({
                    "type": "paused",
                    "message": f"Session paused at Surah {session['surah']}, Ayah {ayah_number}, Word {current_position + 1}. You can resume anytime.",
                    "session_id": session["session_id"],
                    "surah": session["surah"],
                    "ayah": ayah_number,
                    "position": current_position,
                    "word_results": word_results,  # List of {location, status}
                    "accuracy": accuracy,  # {benar, salah, total, accuracy}
                    "tartib_status": session["tartib_status"],
                    "tartib_stats": tartib_stats
                })
                
                # ✅ DON'T close WebSocket - keep connection alive for next recitation
                # User can resume later or start new recitation
                print("✅ Session paused, connection kept alive for resume")
                # break removed - continue listening for messages

            elif mtype == "stop":
                # 🛑 STOP: User selesai recording, session COMPLETED (tidak bisa resume)
                print(f"🛑 Session STOPPED (completed) by user")
                
                # ✅ Get current position
                word_proc = word_processor_instances.get(session["session_id"])
                current_position = word_proc.current_word_index if word_proc else 0
                
                # Process pending queue
                pending_queue = session.get("pending_queue", [])
                while pending_queue:
                    entry = pending_queue.pop(0)
                    delay_until = entry.get("delay_until")
                    if delay_until:
                        await asyncio.sleep(max(0.0, delay_until - time.time()))
                    await websocket.send_json(entry["payload"])
                session["pending_queue"] = []
                session.setdefault("pending_cooldown", {}).clear()
                session["silence_since"] = None

                # Compute accuracy from last alignment
                acc = text_aligner.calculate_accuracy(session.get("last_alignment", []))
                ayah_number = session.get("current_ayah", 1)
                
                # Determine ayah status
                status = "matched" if acc.get("matched", 0.0) >= 55.0 else "mismatched"
                session["verse_status"][ayah_number] = status
                print(f"🔒 STATUS SET: Ayah {ayah_number} = {status} (accuracy: {acc.get('matched', 0.0):.1f}%)")

                # Tartib statistics
                tartib_stats = {
                    "correct": sum(1 for s in session["tartib_status"].values() if s == "correct"),
                    "skipped": sum(1 for s in session["tartib_status"].values() if s == "skipped"),
                    "total": len(session["tartib_status"])
                }
                
                # Send summary to frontend - get results from Redis
                surah_id = session.get("surah")
                word_results = redis_session_manager.get_word_results(session["session_id"], surah=surah_id)
                accuracy = redis_session_manager.get_accuracy(session["session_id"])
                
                await websocket.send_json({
                    "type": "summary",
                    "ayah": ayah_number,
                    "word_results": word_results,  # List of {location, status}
                    "accuracy": accuracy,  # {benar, salah, total, accuracy}
                    "tartib_status": session["tartib_status"],
                    "tartib_stats": tartib_stats,
                    "expected_ayah": session["expected_ayah"]
                })

                # Save to Supabase with status "stopped" (completed, cannot resume)
                # Get word results from Redis to save to database
                word_results_for_db = {}
                surah_id = session.get("surah")
                word_results = redis_session_manager.get_word_results(session["session_id"], surah=surah_id)
                for word_data in word_results:
                    ayah_key = word_data["ayah"]
                    word_idx = word_data["word"]
                    if ayah_key not in word_results_for_db:
                        word_results_for_db[ayah_key] = {}
                    word_results_for_db[ayah_key][word_idx] = word_data["status"]
                
                try:
                    surah_id = session.get("surah")
                    if surah_id:  # ✅ Only save if surah is set
                        user_uuid = session.get("user_uuid")
                        user_email = session.get("user_email")
                        print(f"💾 Saving STOPPED session:")
                        print(f"   Session ID: {session.get('session_id')}")
                        print(f"   User UUID: {user_uuid}")
                        print(f"   User Email: {user_email}")
                        print(f"   Surah: {surah_id}, Ayah: {ayah_number}, Position: {current_position}")
                        
                        await supabase_client.save_session(
                            session_id=session.get("session_id", str(int(time.time()))),
                            user_id=session.get("user_id", "anonymous"),
                            surah_id=surah_id,
                            ayah=ayah_number,
                            position=current_position,
                            matched=acc.get("matched", 0.0),
                            errors=acc.get("errors", 0.0),
                            skipped=acc.get("skipped", 0.0),
                            word_status_map=word_results_for_db,
                            tartib_status=session.get("tartib_status", {}),
                            tartib_stats=tartib_stats,
                            user_uuid=user_uuid,
                            user_email=user_email,
                            status="stopped"
                        )
                        print(f"✅ Session saved to Supabase with status STOPPED")
                    else:
                        print("⚠️ Cannot save session: No surah set")
                    
                    # 🗑️ Clear from Redis (stopped sessions don't need quick resume)
                    redis_client.delete_session(session["session_id"])
                    print(f"🗑️ Cleared from Redis (session completed)")
                except Exception as e:
                    print(f"⚠️ Failed to save stopped session: {e}")

                await websocket.send_json({
                    "type": "completed", 
                    "message": "Session completed. Connection stays open for next recitation.",
                    "session_id": session["session_id"],
                    "surah": session.get("surah"),
                    "accuracy": acc
                })
                
                # ✅ DON'T close WebSocket - keep connection alive for next surah
                # User can immediately start recording another surah
                print("✅ Session completed, connection kept alive for next recitation")
                
                # Reset session state for next recording
                session["audio_buffer"].clear()
                session["transcription_buffer"] = ""
                session["tartib_status"].clear()
                session["verse_status"].clear()
                session["surah"] = None  # Clear surah, ready for next
                session["current_ayah"] = 1
                session["word"] = 0
                
                # break removed - continue listening for next "start" command

            elif mtype == "heartbeat":
                await websocket.send_json({"type": "heartbeat_ack", "timestamp": time.time()})

            else:
                await websocket.send_json({"type": "error", "message": f"Unknown message type: {mtype}"})

    except WebSocketDisconnect:
        print("ℹ️ /ws/recite disconnected (client closed connection)")
    except Exception as e:
        print(f"❌ /ws/recite CRITICAL ERROR: {e}")
        import traceback
        print("📋 Full traceback:")
        traceback.print_exc()
        try:
            await websocket.send_json({
                "type": "error",
                "message": f"Server error: {str(e)}",
                "details": traceback.format_exc()
            })
        except Exception as send_error:
            print(f"❌ Failed to send error to client: {send_error}")

# ==============================================================================
# 📌 SESSION MANAGEMENT API
# ==============================================================================

@app.get("/api/sessions/last/{user_uuid}")
async def get_last_paused_session(user_uuid: str):
    """Get the most recent paused session for a user"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?"
                f"user_uuid=eq.{user_uuid}&"
                f"status=eq.paused&"
                f"order=updated_at.desc&"
                f"limit=1",
                headers=supabase_client.headers
            )
            
            if response.status_code == 200:
                sessions = response.json()
                if sessions:
                    return {"success": True, "session": sessions[0]}
            
            return {"success": False, "message": "No paused session found"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/api/sessions/all/{user_uuid}")
async def get_all_paused_sessions(user_uuid: str):
    """Get all paused sessions for a user"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?"
                f"user_uuid=eq.{user_uuid}&"
                f"status=eq.paused&"
                f"order=updated_at.desc&"
                f"limit=50",  # Last 50 sessions
                headers=supabase_client.headers
            )
            
            if response.status_code == 200:
                sessions = response.json()
                return {
                    "success": True,
                    "sessions": sessions,
                    "count": len(sessions)
                }
            
            return {"success": False, "message": "Failed to fetch sessions"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete/Stop a paused session"""
    try:
        async with httpx.AsyncClient() as client:
            # Delete from database
            response = await client.delete(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?"
                f"session_id=eq.{session_id}",
                headers=supabase_client.headers
            )
            
            if response.status_code in [200, 204]:
                # Also delete from Redis cache if exists
                redis_client.delete_session(session_id)
                return {"success": True, "message": "Session deleted"}
            
            return {"success": False, "message": f"Failed to delete: {response.status_code}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/sessions/resume")
async def resume_session_api(request: dict):
    """
    🔄 Resume a paused session and restore word colors
    
    Request body:
    {
        "session_id": "session_1763962863",
        "user_uuid": "fe151d81-3eaa-4500-ab88-541f130a7395"
    }
    
    Response:
    {
        "success": true,
        "session": {
            "session_id": "session_123",
            "surah": 1,
            "ayah": 2,
            "word": 5,
            "benar_count": 10,
            "salah_count": 2
        },
        "word_results": [
            {"location": "1:1:1", "status": "benar", "color": "green"},
            {"location": "1:1:2", "status": "salah", "color": "red"}
        ],
        "source": "redis" | "database"
    }
    """
    try:
        session_id = request.get("session_id")
        user_uuid = request.get("user_uuid")
        
        if not session_id or not user_uuid:
            return {
                "success": False,
                "error": "session_id and user_uuid required"
            }
        
        print(f"🔄 Attempting to resume session: {session_id}")
        
        # 1. Try Redis first (fast path - if still cached)
        if redis_client.is_available():
            redis_session = redis_session_manager.get_session(session_id)
            
            if redis_session and redis_session.get("user_id") == user_uuid:
                print(f"✅ Session found in Redis (fast path)")
                
                # Update status to active
                redis_client.client.hset(f"{session_id}-s", "status", "active")  # ✅ NEW FORMAT
                
                # Get word results from Redis
                word_results_raw = redis_session_manager.get_word_results(session_id)
                word_results = []
                for wr in word_results_raw:
                    word_results.append({
                        "location": wr["location"],
                        "status": wr["status"],
                        "color": "green" if wr["status"] == "benar" else "red"
                    })
                
                return {
                    "success": True,
                    "session": redis_session,
                    "word_results": word_results,
                    "source": "redis",
                    "message": "Session resumed from cache"
                }
        
        # 2. Redis expired → Load from Database
        print(f"📂 Loading session {session_id} from database...")
        
        if not supabase_client.enabled:
            return {
                "success": False,
                "error": "Supabase not configured"
            }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?"
                f"session_id=eq.{session_id}&"
                f"user_uuid=eq.{user_uuid}",
                headers=supabase_client.headers
            )
            
            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"Failed to fetch session: {response.status_code}"
                }
            
            sessions = response.json()
            if not sessions or len(sessions) == 0:
                return {
                    "success": False,
                    "error": "Session not found"
                }
            
            db_session = sessions[0]
        
        # Extract data
        session_data = db_session.get("data", {})
        word_status_map = session_data.get("word_status_map", {})
        counters = session_data.get("counters", {
            "benar": 0,
            "salah": 0,
            "total": 0
        })
        
        print(f"📦 Found session in database:")
        print(f"   Surah: {db_session['surah_id']}, Ayah: {db_session['ayah']}")
        print(f"   Ayahs with colors: {len(word_status_map)}")
        print(f"   Counters: {counters}")
        
        # 3. Restore to Redis
        if redis_client.is_available():
            # Restore session metadata
            redis_client.client.hset(f"{session_id}-s", mapping={  # ✅ NEW FORMAT
                "id": session_id,
                "user_id": user_uuid,
                "surah": str(db_session["surah_id"]),
                "ayah": str(db_session["ayah"]),
                "word": str(db_session.get("position", 0)),
                "benar_count": str(counters.get("benar", 0)),
                "salah_count": str(counters.get("salah", 0)),
                "total_words": str(counters.get("total", 0)),
                "status": "active"
            })
            redis_client.client.expire(f"{session_id}-s", 86400)  # ✅ NEW FORMAT
            
            # Restore word results (IMPORTANT: This restores all colors!)
            # ✅ NEW: Use surah-based format (q:surah)
            surah_id = db_session['surah_id']
            redis_client.save_surah_results_batch(surah_id, word_status_map, ttl=86400)
        
        # 3.5. Update database: Set status=active and updated_at=NOW
        # ✅ This makes the resumed session become "latest"
        async with httpx.AsyncClient() as client:
            await client.patch(
                f"{supabase_client.supabase_url}/rest/v1/live_sessions?"
                f"session_id=eq.{session_id}",
                headers=supabase_client.headers,
                json={
                    "status": "active",
                    "updated_at": "now()"  # ← Makes this session "latest"
                }
            )
        
        print(f"✅ Session marked as active and moved to latest")
        
        # 4. Prepare response with all word colors
        word_results = []
        for ayah, words in word_status_map.items():
            for word, status in words.items():
                word_results.append({
                    "location": f"{db_session['surah_id']}:{ayah}:{word}",
                    "status": status,
                    "color": "green" if status == "benar" else "red"
                })
        
        session_info = {
            "session_id": session_id,
            "surah": db_session["surah_id"],
            "ayah": db_session["ayah"],
            "word": db_session.get("position", 0),
            "benar_count": counters.get("benar", 0),
            "salah_count": counters.get("salah", 0),
            "total_words": counters.get("total", 0),
            "status": "active"
        }
        
        print(f"✅ Session restored: {len(word_results)} word colors")
        
        return {
            "success": True,
            "session": session_info,
            "word_results": word_results,
            "source": "database",
            "message": f"Session restored from database with {len(word_results)} word colors"
        }
        
    except Exception as e:
        print(f"❌ Error resuming session: {e}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "error": str(e)
        }


# ==============================================================================
# 📖 MUSHAF SLIDING PAGES HTTP API (Fast loading)
# ==============================================================================

@app.get(
    "/api/websockets",
    response_model=WebsocketCatalogResponse,
    tags=["Streaming"],
    summary="List documented WebSocket channels",
    description="Returns the same catalog published under the OpenAPI x-websocket-catalog extension.",
)
async def get_websocket_docs():
    catalog = [WebsocketChannel(**entry) for entry in get_websocket_catalog()]
    return WebsocketCatalogResponse(catalog=catalog)


@app.get(
    "/api/mushaf/page/{page_number}",
    response_model=MushafPageResponse,
    tags=["Mushaf"],
    summary="Load Mushaf page layout",
    description="Returns lines and words for a given Mushaf Madinah page (1-604).",
)
async def get_mushaf_page_api(page_number: int):
    """
    HTTP API endpoint to get Mushaf page data (faster than WebSocket)
    For Tarteel-like sliding pages
    """
    if page_number < 1 or page_number > 604:
        return {
            "page": page_number,
            "total_lines": 0,
            "lines": [],
            "error": "Page number must be between 1 and 604",
        }

    page_data = await text_aligner.get_mushaf_page(page_number)
    page_data.setdefault("page", page_number)
    page_data.setdefault("lines", [])
    page_data.setdefault("total_lines", len(page_data["lines"]))
    return page_data


# ==============================================================================
# 📖 MUSHAF SLIDING PAGES WEBSOCKET (Tarteel-like)
# ==============================================================================

@app.websocket("/ws/mushaf")
async def websocket_mushaf(websocket: WebSocket):
    """
    WebSocket endpoint for Mushaf sliding pages with word-by-word verification
    Like Tarteel app - swipe pages, verify each word
    """
    from .websocket_mushaf import MushafWebSocketHandler
    
    handler = MushafWebSocketHandler(
        websocket=websocket,
        whisper_service=whisper_service,
        text_aligner=text_aligner
    )
    
    await handler.handle()


setup_custom_openapi(app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
