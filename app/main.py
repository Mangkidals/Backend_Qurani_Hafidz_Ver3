import asyncio
import base64
import json
import os
import time
from typing import Dict, List
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import torch
import numpy as np
from dotenv import load_dotenv
from .whisper_service import WhisperService
from .text_alignment import TextAligner
from .vad_service import VADService
from .supabase_client import SupabaseClient
from .word_processor import WordProcessor
from .redis_client import redis_client
from .core.quran_preloader_fixed import QuranPreloaderFixed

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

# Initialize Quran Preloader (LAZY LOADING per session)
quran_preloader = None

@app.on_event("startup")
async def startup_event():
    """Initialize services on startup (LAZY LOADING - load when user opens recite)"""
    global quran_preloader
    
    print("=" * 60)
    print("STARTUP: Initializing Services")
    print("=" * 60)
    
    if redis_client.is_available():
        # Initialize preloader for lazy loading
        quran_preloader = QuranPreloaderFixed(redis_client)
        print("[OK] QuranPreloader initialized (LAZY LOADING per session)")
        print("     Key format: {session_id}-q (Quran data)")
        print("     Key format: {session_id}-s (Session metadata)")
    else:
        print("[WARN] Redis not available")
    
    print("=" * 60)


async def load_quran_for_session(session_id: str, surah: int) -> dict:
    """
    Load Quran data for a specific session (LAZY LOADING)
    Key: {session_id}-q
    
    IMPORTANT: Validates that cached data matches requested surah
    """
    if not redis_client.is_available() or not quran_preloader:
        return {}
    
    key = f"{session_id}-q"
    
    # Check if already loaded for this session
    existing = redis_client.client.get(key)
    if existing:
        cached_data = json.loads(existing)
        # ✅ VALIDATE: Check if cached data is for the correct surah
        if cached_data:
            # Get first word's surah to verify
            first_key = next(iter(cached_data.keys()), None)
            if first_key:
                cached_surah = int(first_key.split(":")[0])
                if cached_surah == surah:
                    print(f"[CACHE HIT] {key} - surah {surah} ({len(cached_data)} words)")
                    return cached_data
                else:
                    print(f"[CACHE MISMATCH] {key} has surah {cached_surah}, need surah {surah} - reloading...")
                    # Delete old cache
                    redis_client.client.delete(key)
    
    # Load from Supabase
    print(f"[LOADING] Surah {surah} for session {session_id}...")
    surah_data = await quran_preloader.load_surah_from_supabase(surah, force_reload=True)
    
    if surah_data:
        # Save to Redis with session-specific key
        redis_client.client.set(key, json.dumps(surah_data, ensure_ascii=False), ex=86400)  # 24h TTL
        print(f"[OK] Saved {len(surah_data)} words for surah {surah} to {key}")
    
    return surah_data


def save_session_metadata(session_id: str, data: dict):
    """
    Save session metadata to Redis Hash
    Key: {session_id}-s
    
    Fields:
    - surah, ayah, word, location, mode, etc. (simple values)
    - word_status_map: JSON string of {ayah: {word_index: status}}
    - stats: JSON string of statistics
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-s"
    data["updated_at"] = time.time()
    
    # Convert complex objects to JSON strings
    mapping = {}
    for k, v in data.items():
        if isinstance(v, dict):
            mapping[k] = json.dumps(v, ensure_ascii=False)
        elif v is None:
            mapping[k] = ""
        else:
            mapping[k] = str(v)
    
    redis_client.client.hset(key, mapping=mapping)
    redis_client.client.expire(key, 86400 * 7)  # 7 days TTL
    print(f"[REDIS] Session metadata saved: {key}")
    return True


def get_session_metadata(session_id: str) -> dict:
    """
    Get session metadata from Redis Hash
    Parses JSON fields back to dicts
    """
    if not redis_client.is_available():
        return {}
    
    key = f"{session_id}-s"
    data = redis_client.client.hgetall(key)
    if not data:
        return {}
    
    # Parse JSON fields
    result = {}
    json_fields = ["word_status_map", "stats", "verse_status", "tartib_status"]
    for k, v in data.items():
        if k in json_fields and v:
            try:
                result[k] = json.loads(v)
            except:
                result[k] = {}
        elif v == "":
            result[k] = None
        else:
            # Try to parse numbers
            try:
                if "." in v:
                    result[k] = float(v)
                else:
                    result[k] = int(v)
            except:
                result[k] = v
    
    return result


def update_word_status(session_id: str, ayah: int, word_index: int, status: str):
    """
    Update single word status in Redis Hash
    Status: "matched", "mismatched", "skipped", "processing", "pending"
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-s"
    
    # Get current word_status_map
    current = redis_client.client.hget(key, "word_status_map")
    word_status_map = json.loads(current) if current else {}
    
    # Update word status
    ayah_key = str(ayah)
    if ayah_key not in word_status_map:
        word_status_map[ayah_key] = {}
    word_status_map[ayah_key][str(word_index)] = status
    
    # Save back
    redis_client.client.hset(key, "word_status_map", json.dumps(word_status_map, ensure_ascii=False))
    redis_client.client.hset(key, "updated_at", str(time.time()))
    
    return True


def update_session_stats(session_id: str, stats: dict):
    """
    Update session statistics in Redis Hash
    stats: {total_words_read, matched, mismatched, skipped, accuracy, ayahs_completed, ...}
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-s"
    redis_client.client.hset(key, "stats", json.dumps(stats, ensure_ascii=False))
    redis_client.client.hset(key, "updated_at", str(time.time()))
    return True


def update_session_location(session_id: str, surah: int, ayah: int, word: int, position: int = None):
    """
    Update current location in Redis Hash
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-s"
    location = f"{surah}:{ayah}:{word}"
    mapping = {
        "surah": str(surah),
        "ayah": str(ayah),
        "word": str(word),
        "location": location,
        "updated_at": str(time.time())
    }
    if position is not None:
        mapping["position"] = str(position)
    redis_client.client.hset(key, mapping=mapping)
    return True

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize core services
model_path = os.getenv("MODEL_PATH", r"D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani\app\whisper-base-ar-quran")
whisper_service = WhisperService(model_path=model_path)
text_aligner = TextAligner()
vad_service = VADService()
supabase_client = SupabaseClient()

# Initialize word processor for per-word processing
word_processor_instances = {}  # session_id -> WordProcessor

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


@app.get("/")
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


@app.post("/live/start/{surah_id}/{ayah}")
async def start_session(surah_id: int, ayah: int, request: dict):
    """Start new recitation session - compatible with Flutter frontend"""
    # Simple session ID tanpa prefix
    session_id = f"{abs(hash(str(request)))}_{int(time.time())}"
    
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
        surah_id = session_data.get("surah", 36)
        ayah = session_data.get("ayah", 1)
        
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
                is_final=True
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
                    session_id = connection_data.get("session_id") or f"session_{hash(str(connection_data))}"
                    await supabase_client.save_transcript(
                        session_id=session_id,
                        transcript=transcription,
                        is_final=False
                    )
                    
                    # Send progress feedback
                    await websocket.send_json({
                        "type": "progress",
                        "surah": connection_data.get("surah", 1),  # ✅ Kirim surah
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
        
        # ✅ Calculate accuracy metrics DYNAMICALLY from word_status_map
        word_status_map = session_data.get("word_status_map", {})
        total_words = 0
        matched_words = 0
        error_words = 0
        skipped_words = 0
        
        for ayah_key, words in word_status_map.items():
            for word_idx, status in words.items():
                total_words += 1
                if status == "correct":
                    matched_words += 1
                elif status == "incorrect":
                    error_words += 1
                elif status == "skipped":
                    skipped_words += 1
        
        # Calculate percentages
        if total_words > 0:
            matched_pct = (matched_words / total_words) * 100
            errors_pct = (error_words / total_words) * 100
            skipped_pct = (skipped_words / total_words) * 100
        else:
            matched_pct = 0.0
            errors_pct = 0.0
            skipped_pct = 0.0
        
        summary = {
            "type": "summary",
            "matched": round(matched_pct, 1),
            "errors": round(errors_pct, 1),
            "skipped": round(skipped_pct, 1),
            "total_words": total_words,
            "matched_words": matched_words,
            "error_words": error_words,
            "skipped_words": skipped_words
        }
        
        # Save to Supabase
        await supabase_client.save_session(
            session_id=session_id,
            user_name=session_data.get("user_name"),
            surah_id=session_data["surah"],
            ayah=session_data.get("current_ayah", session_data.get("ayah", 1)),
            matched=summary["matched"],
            errors=summary["errors"],
            skipped=summary["skipped"],
            position=session_data.get("current_word", 1) - 1,
            location=session_data.get("location"),
            mode=session_data.get("mode", "surah"),
            page_number=session_data.get("page_number"),
            juz_number=session_data.get("juz_number"),
            user_uuid=session_data.get("user_uuid"),
            word_status_map=word_status_map,
            status="completed"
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

    # Per-connection session state
    # Session ID: simple format tanpa prefix (e.g., "abc123" bukan "session_abc123")
    session = {
        "surah": 36,
        "current_ayah": 1,
        "audio_buffer": [],
        "verses": [],
        "last_alignment": [],
        "expected_ayah": 1,
        "session_id": f"{int(time.time())}",  # Simple ID tanpa prefix
        "user_id": "anonymous",
        # Config defaults (akan di-override oleh client saat start)
        "window_size": 2,
        "min_confidence": 0.30,
        "confirmation_buffer": {},
        "confirmation_threshold": 2,
        "tie_margin": 0.05,
        "processing_delay": 0.8,
        "stuck_count": 0,
        "stuck_threshold": 5,
        "pending_queue": [],
        "pending_cooldown": {},
        "silence_since": None,
        "hold_duration": 3.0,
        "buffer_duration": 0.0,
    }

    sample_rate = 16000
    chunk_duration = 1.5  # ⚡ Reduced from 3.0s to 1.5s for faster response
    required_samples = int(sample_rate * chunk_duration)
    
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
            await websocket.send_json(pending["payload"])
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
                word_status = word_result["status"]  # matched, mismatched, close
                word_ayah = word_result["ayah"]
                word_idx = word_result["word_index"]
                
                # 💾 SAVE TO REDIS: Update word status immediately
                update_word_status(
                    session["session_id"],
                    word_ayah,
                    word_idx,
                    word_status
                )
                
                # Update session memory
                if "word_status_map" not in session:
                    session["word_status_map"] = {}
                if word_ayah not in session["word_status_map"]:
                    session["word_status_map"][word_ayah] = {}
                session["word_status_map"][word_ayah][word_idx] = word_status
                
                # Update current word position
                session["current_word"] = word_idx + 1
                session["current_ayah"] = word_ayah
                
                # ✅ Update location in Redis
                update_session_location(
                    session["session_id"],
                    session["surah"],
                    word_ayah,
                    word_idx + 1,
                    position=word_idx  # position is 0-indexed
                )
                
                # ✅ Save to Supabase every 5 words (persist position in case of disconnect)
                total_words_processed = session.get("total_words_processed", 0) + 1
                session["total_words_processed"] = total_words_processed
                if total_words_processed % 5 == 0:
                    try:
                        current_location = f"{session['surah']}:{word_ayah}:{word_idx + 1}"
                        await supabase_client.save_session(
                            session_id=session["session_id"],
                            user_name=session.get("user_name", "anonymous"),
                            surah_id=session["surah"],
                            ayah=word_ayah,
                            matched=0.0,
                            errors=0.0,
                            skipped=0.0,
                            position=word_idx,
                            location=current_location,
                            mode=session.get("mode", "surah"),
                            page_number=session.get("page_number"),
                            juz_number=session.get("juz_number"),
                            user_uuid=session.get("user_uuid"),
                            word_status_map=session.get("word_status_map", {}),
                            status="active"
                        )
                        print(f"💾 Auto-save to Supabase: word {total_words_processed}, location {current_location}")
                    except Exception as e:
                        print(f"⚠️ Auto-save failed: {e}")
                
                await websocket.send_json({
                    "type": "word_feedback",
                    "surah": session["surah"],  # ✅ PENTING: Kirim surah untuk key composite
                    "ayah": word_ayah,
                    "word_index": word_idx,
                    "expected_word": word_result["expected_word"],
                    "transcribed_word": word_result["transcribed_word"],
                    "status": word_status,
                    "similarity": word_result["similarity"],
                    "total_words": word_result["total_words"],
                    "is_complete": word_result["is_complete"]
                })
                print(f"📝 Word {word_idx+1}/{word_result['total_words']}: {word_status} (similarity: {word_result['similarity']:.2f})")
            
            # Jika ayah selesai, load ayah berikutnya
            if word_results and word_results[-1]["is_complete"]:
                next_ayah = word_proc.current_ayah + 1
                completed_ayah = word_proc.current_ayah
                await word_proc.load_ayah_words(session["surah"], next_ayah)
                print(f"📖 Loaded next ayah: {next_ayah}")
                
                # ✅ UPDATE: Save progress to Supabase on every ayah completion
                try:
                    current_location = f"{session['surah']}:{next_ayah}:1"
                    session["location"] = current_location
                    session["current_ayah"] = next_ayah
                    session["current_word"] = 1
                    
                    await supabase_client.save_session(
                        session_id=session["session_id"],
                        user_name=session.get("user_name", "anonymous"),
                        surah_id=session["surah"],
                        ayah=next_ayah,
                        matched=session.get("stats", {}).get("accuracy", 0.0),
                        errors=0.0,
                        skipped=0.0,
                        position=0,
                        location=current_location,
                        mode=session.get("mode", "surah"),
                        page_number=session.get("page_number"),
                        juz_number=session.get("juz_number"),
                        user_uuid=session.get("user_uuid"),
                        word_status_map=session.get("word_status_map", {}),
                        status="active"
                    )
                    print(f"💾 Saved progress to Supabase: ayah {next_ayah}, location {current_location}")
                except Exception as e:
                    print(f"⚠️ Failed to save progress to Supabase: {e}")
                
                # Kirim notifikasi ayah complete ke frontend
                await websocket.send_json({
                    "type": "ayah_complete",
                    "surah": session["surah"],  # ✅ Kirim surah
                    "ayah": completed_ayah,
                    "next_ayah": next_ayah
                })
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
        
        # Define search window (Tarteel-style: current + next only, minimal backward)
        # window_size=1 means: expected and expected+1 (2 ayahs forward-focused)
        search_start = max(1, expected - max(0, window_size - 1))  # Minimal backward (0 if window=1)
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
        
        max_leap = session.get("max_leap", 3)
        base_leap_conf = session.get("leap_confidence")
        leap_confidence = max(base_leap_conf if base_leap_conf is not None else min_confidence + 0.12, min_confidence + 0.05)
        leap_delta = session.get("leap_delta", 0.08)
        max_backtrack = session.get("max_backtrack", 1)
        base_back_conf = session.get("backtrack_confidence")
        backtrack_confidence = max(base_back_conf if base_back_conf is not None else min_confidence + 0.1, min_confidence + 0.05)

        jump = abs(best_ayah - expected)

        if best_ayah > expected and jump > max_leap:
            score_gap = best_score - (expected_score or 0.0)
            if best_score < leap_confidence or score_gap < leap_delta:
                print(
                    f"⏹️ Jump {jump} ayahs ignored (score={best_score:.2f}, gap={score_gap:.2f}, expected={expected_score or 0.0:.2f})"
                )
                session.setdefault("rejection_log", []).append({**diagnostics, "rejected_reason": "leap_blocked", "score": best_score, "gap": score_gap, "target": best_ayah})
                session["rejection_log"] = session["rejection_log"][-10:]
                consume_buffer(max(1, min(slice_end // 3, int(sample_rate * 0.8))))
                return

        if best_ayah < expected - max_backtrack:
            if best_score < backtrack_confidence:
                print(
                    f"⏹️ Backtrack to ayah {best_ayah} ignored (score={best_score:.2f}, needed ≥{backtrack_confidence:.2f})"
                )
                session.setdefault("rejection_log", []).append({**diagnostics, "rejected_reason": "backtrack_blocked", "score": best_score, "target": best_ayah})
                session["rejection_log"] = session["rejection_log"][-10:]
                consume_buffer(max(1, min(slice_end // 3, int(sample_rate * 0.8))))
                return

        # ⚠️ CONFIDENCE CHECK with FALLBACK
        strong_confidence = best_score >= (min_confidence + 0.08)
        moderate_confidence = best_score >= min_confidence

        if not moderate_confidence:
            if best_score >= 0.30:
                print(f"⚠️ Low confidence ({best_score:.2f}), but accepting (fallback mode)")
            else:
                session.setdefault("rejection_log", []).append({**diagnostics, "rejected_reason": "low_similarity", "score": best_score})
                session["rejection_log"] = session["rejection_log"][-10:]
                print(f"❌ Very low confidence ({best_score:.2f}), ignoring transcription")
                consume_buffer(max(1, min(slice_end // 2, int(sample_rate * 1.2))))
                return
        else:
            print(f"✅ Best match: Ayah {best_ayah} with score {best_score:.2f}")

        acc = text_aligner.calculate_accuracy(best_words)
        matched_pct = acc.get("matched", 0.0)
        
        # 🛡️ CONFIRMATION BUFFER: Require multiple detections to prevent false jumps
        confirmation_buffer = session.get("confirmation_buffer", {})
        confirmation_threshold = session.get("confirmation_threshold", 2)
        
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
            print(f"⏳ Ayah {best_ayah} pending confirmation ({confirmation_buffer[best_ayah]}/{required_count})")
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
                if improvement < delta and pending.get("count", 1) < patience and best_score < (min_confidence + delta):
                    pending["count"] = pending.get("count", 1) + 1
                    pending["best_score"] = max(pending.get("best_score", 0.0), best_score)
                    session["alignment_pending"] = pending
                    print(f"⏳ Alignment pending for ayah {best_ayah} (Δ={improvement:.3f}, {pending['count']}/{patience})")
                    consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                    return
                pending["best_score"] = max(pending.get("best_score", 0.0), best_score)
                session["alignment_pending"] = pending
            else:
                session["alignment_pending"] = {"ayah": best_ayah, "best_score": best_score, "count": 1}
                if best_score < (min_confidence + delta):
                    print(f"⏳ Alignment warm-up for ayah {best_ayah} (score {best_score:.2f})")
                    consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                    allow_emit = False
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
                
                if session["stuck_count"] >= session.get("stuck_threshold", 5):
                    print(f"🔄 STUCK! Resetting expected_ayah to {best_ayah + 1}")
                    session["expected_ayah"] = best_ayah + 1
                    session["stuck_count"] = 0
            else:
                session["stuck_count"] = 0
        else:
            session["stuck_count"] = 0
        
        session["last_detected_ayah"] = best_ayah

        # Live update: Only assign GREEN during progress. Never assign RED here.
        # If confidence is insufficient, keep it white and wait for better audio or stop.
        if best_ayah not in session.get("verse_status", {}):
            if matched_pct >= 60.0:
                session["verse_status"][best_ayah] = "matched"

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
            "surah": session.get("surah", 1),  # ✅ Kirim surah untuk key composite
            "ayah": best_ayah,
            "words": best_words,
            "transcription": transcription,
            "expected_ayah": tartib_result["expected_ayah"],
            # NOTE: verse_status_map dan tartib_status DIHAPUS
            # Karena menyebabkan ayah ter-highlight padahal tidak perlu
            # Frontend hanya perlu word-level highlighting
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
                session["surah"] = int(message.get("surah", 36))
                session["current_ayah"] = int(message.get("ayah", 1))
                session["current_word"] = int(message.get("word", 1))
                session["audio_buffer"] = []
                session["verses"] = await text_aligner.get_surah_verses(session["surah"]) or []
                
                # MODE: surah, page, or juz
                session["mode"] = message.get("mode", "surah")
                session["page_number"] = int(message.get("page_number")) if message.get("page_number") else None
                session["juz_number"] = int(message.get("juz_number")) if message.get("juz_number") else None
                
                # LOCATION: Format "surah:ayah:word" (e.g., "36:1:5")
                session["location"] = f"{session['surah']}:{session['current_ayah']}:{session['current_word']}"
                
                # USER INFO - Fetch from user_profiles if user_uuid provided
                session["user_uuid"] = message.get("user_uuid")
                session["user_email"] = message.get("user_email", "")
                session["user_name"] = "anonymous"
                
                if session["user_uuid"]:
                    # Fetch user profile from Supabase
                    user_profile = await supabase_client.get_user_profile(session["user_uuid"])
                    if user_profile:
                        session["user_name"] = user_profile.get("full_name") or user_profile.get("email", "anonymous")
                        session["user_email"] = user_profile.get("email", session["user_email"])
                        print(f"[USER] Loaded profile: {session['user_name']} ({session['user_email']})")
                    else:
                        print(f"[USER] Profile not found for {session['user_uuid']}, using anonymous")
                
                session["user_id"] = session["user_name"]  # Use name as user_id for display
                
                # 📖 LAZY LOAD: Load Quran data untuk surah ini saja ke Redis
                # Key: {session_id}-q
                quran_data = await load_quran_for_session(session["session_id"], session["surah"])
                print(f"[QURAN] Loaded {len(quran_data)} words for surah {session['surah']}")
                
                # ✅ CHECK: Apakah ada session sebelumnya untuk user+surah ini?
                # Jika ada, RESTORE word_status_map dan stats (TIDAK RESET)
                existing_session = get_session_metadata(session["session_id"])
                existing_surah = int(existing_session.get("surah", 0)) if existing_session else 0
                print(f"[DEBUG] Session ID: {session['session_id']}")
                print(f"[DEBUG] Requested surah: {session['surah']}, Existing surah: {existing_surah}")
                print(f"[DEBUG] Existing session data: {bool(existing_session)}")
                
                if existing_session and existing_surah == session["surah"]:
                    # Session sudah ada untuk surah ini, restore data
                    session["word_status_map"] = existing_session.get("word_status_map", {})
                    session["stats"] = existing_session.get("stats", {})
                    session["current_ayah"] = int(existing_session.get("ayah", session["current_ayah"]))
                    session["current_word"] = int(existing_session.get("word", session["current_word"]))
                    session["location"] = existing_session.get("location", session["location"])
                    word_count = sum(len(words) for words in session["word_status_map"].values()) if session["word_status_map"] else 0
                    print(f"[RESTORE] Session {session['session_id']} restored:")
                    print(f"          - Surah: {session['surah']}")
                    print(f"          - Location: {session['location']}")
                    print(f"          - Word status: {len(session['word_status_map'])} ayahs, {word_count} words colored")
                else:
                    # Session baru atau surah berbeda, initialize fresh
                    if existing_session and existing_surah != session["surah"]:
                        print(f"[RESET] Surah changed from {existing_surah} to {session['surah']} - clearing word status")
                    session["word_status_map"] = {}
                    session["stats"] = {
                        "total_words_read": 0,
                        "matched": 0,
                        "mismatched": 0,
                        "skipped": 0,
                        "accuracy": 0.0,
                        "ayahs_completed": 0,
                        "time_started": time.time()
                    }
                    print(f"[NEW] Session {session['session_id']} created fresh for surah {session['surah']}")
                
                # 💾 SAVE SESSION METADATA ke Redis
                # Key: {session_id}-s
                save_session_metadata(session["session_id"], {
                    "surah": session["surah"],
                    "ayah": session["current_ayah"],
                    "word": session["current_word"],
                    "location": session["location"],
                    "mode": session["mode"],
                    "page_number": session["page_number"],
                    "juz_number": session["juz_number"],
                    "user_id": session["user_id"],
                    "user_name": session["user_name"],
                    "user_uuid": session["user_uuid"],
                    "user_email": session["user_email"],
                    "word_status_map": session["word_status_map"],
                    "stats": session["stats"],
                    "status": "active",
                    "created_at": existing_session.get("created_at", time.time()) if existing_session else time.time(),
                })
                
                # 💾 SAVE to Supabase (create session record)
                try:
                    await supabase_client.save_session(
                        session_id=session["session_id"],
                        user_name=session["user_name"],
                        surah_id=session["surah"],
                        ayah=session["current_ayah"],
                        matched=0.0,
                        errors=0.0,
                        skipped=0.0,
                        position=session["current_word"] - 1,
                        location=session["location"],
                        mode=session["mode"],
                        page_number=session["page_number"],
                        juz_number=session["juz_number"],
                        user_uuid=session["user_uuid"],
                        status="active"
                    )
                    print(f"[SUPABASE] Session {session['session_id']} created - mode: {session['mode']}, location: {session['location']}")
                except Exception as e:
                    print(f"[WARN] Failed to save session to Supabase: {e}")
                
                # 📝 Initialize word processor for per-word processing
                word_proc = WordProcessor(text_aligner)
                await word_proc.load_ayah_words(session["surah"], 1)  # Load first ayah
                word_processor_instances[session["session_id"]] = word_proc
                print(f"[WordProcessor] Initialized for session {session['session_id']}")
                
                # 🎯 TARTIB: Reset tartib evaluation state
                session["tartib_status"] = {}
                session["expected_ayah"] = session["current_ayah"]  # Start from specified ayah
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
                
                # 🎯 CONFIG: Allow client to configure search parameters (DYNAMIC - tidak hardcoded)
                session["window_size"] = int(message.get("window_size", 1))  # Default: 1 ayah (like Tarteel)
                session["min_confidence"] = float(message.get("min_confidence", 0.30))  # Default: 30%
                session["confirmation_threshold"] = int(message.get("confirmation_threshold", 2))  # Default: 2 detections
                session["tie_margin"] = float(message.get("tie_margin", 0.05))  # 5% prefer expected ayah
                session["processing_delay"] = float(message.get("processing_delay", 0.8))  # 0.8s delay for UX
                session["stuck_threshold"] = int(message.get("stuck_threshold", 5))  # Max stuck before reset
                session["queue_min_duration"] = float(message.get("queue_min_duration", 0.8))
                session["max_buffer_duration"] = float(message.get("max_buffer_duration", 4.5))
                session["max_chunk_duration"] = float(message.get("max_chunk_duration", 3.0))
                session["alignment_patience"] = int(message.get("alignment_patience", 3))
                session["alignment_delta"] = float(message.get("alignment_delta", 0.05))
                session["leap_margin"] = float(message.get("leap_margin", 0.06))
                session["success_overlap"] = float(message.get("success_overlap", 0.5))
                session["max_leap"] = int(message.get("max_leap", 3))
                session["max_backtrack"] = int(message.get("max_backtrack", 1))
                session["leap_confidence"] = float(message.get("leap_confidence", session["min_confidence"] + 0.12))
                session["leap_delta"] = float(message.get("leap_delta", 0.08))
                session["backtrack_confidence"] = float(message.get("backtrack_confidence", session["min_confidence"] + 0.1))
                session["cooldown_window"] = float(message.get("cooldown_window", 2.5))
                session["hold_duration"] = float(message.get("hold_duration", 3.0))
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
                
                await websocket.send_json({
                    "type": "started",
                    "session_id": session["session_id"],
                    "surah": session["surah"],
                    "ayah": session["current_ayah"],
                    "word": session["current_word"],
                    "location": session["location"],
                    "mode": session["mode"],
                    "page_number": session["page_number"],
                    "juz_number": session["juz_number"],
                    "word_status_map": session["word_status_map"],  # ✅ Kirim word colors ke frontend
                    "stats": session["stats"],  # ✅ Kirim stats ke frontend
                    "message": "Recording started. Send audio chunks as base64 via type=audio",
                    "expected_ayah": session["current_ayah"],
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
                audio_bytes = base64.b64decode(b64)
                audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
                audio_float = (audio_array.astype(np.float32) / 32768.0).tolist()
                session["audio_buffer"].extend(audio_float)
                max_buffer_samples = int(sample_rate * session.get("max_buffer_duration", 4.5))
                if len(session["audio_buffer"]) > max_buffer_samples:
                    session["audio_buffer"] = session["audio_buffer"][-max_buffer_samples:]
                session["buffer_duration"] = len(session["audio_buffer"]) / sample_rate
                
                # 🚀 CONTINUOUS REAL-TIME PROCESSING: Process setiap audio chunk masuk
                # Tidak menunggu stop recording, langsung process dan kirim feedback
                await process_buffer_and_emit_progress()

            elif mtype == "stop":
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
                
                # CHECK: Only set status if ayah doesn't have permanent status yet
                if ayah_number not in session["verse_status"]:
                    # Determine permanent ayah status (no 'skipped' here)
                    status = "matched" if acc.get("matched", 0.0) > 60 else "mismatched"
                    
                    # Save to session memory (PERMANENT)
                    session["verse_status"][ayah_number] = status
                    print(f"🔒 PERMANENT STATUS SET: Ayah {ayah_number} = {status}")
                else:
                    # Keep existing permanent status
                    status = session["verse_status"][ayah_number]
                    print(f"✅ KEEPING PERMANENT STATUS: Ayah {ayah_number} = {status} (NOT CHANGED)")

                # 🎯 TARTIB: Get tartib statistics
                tartib_stats = {
                    "correct": sum(1 for s in session["tartib_status"].values() if s == "correct"),
                    "skipped": sum(1 for s in session["tartib_status"].values() if s == "skipped"),
                    "total": len(session["tartib_status"])
                }
                
                # Send summary to frontend (simplified - no ayah highlighting data)
                await websocket.send_json({
                    "type": "summary",
                    "ayah": ayah_number,
                    "matched": acc.get("matched", 0.0),
                    "errors": acc.get("errors", 0.0),
                    "skipped": acc.get("skipped", 0.0),
                    "expected_ayah": session["expected_ayah"],
                    # NOTE: verse_status_map dan tartib_status DIHAPUS dari response
                    # Hanya kirim statistik sederhana
                })

                # Update location to final position
                final_word = session.get("current_word", 1)
                final_location = f"{session.get('surah', 36)}:{ayah_number}:{final_word}"
                session["location"] = final_location
                
                # Save to Supabase with full data
                try:
                    await supabase_client.save_session(
                        session_id=session.get("session_id", f"{int(time.time())}"),
                        user_name=session.get("user_name", "anonymous"),
                        surah_id=session.get("surah", 36),
                        ayah=ayah_number,
                        matched=acc.get("matched", 0.0),
                        errors=acc.get("errors", 0.0),
                        skipped=acc.get("skipped", 0.0),
                        position=final_word - 1,
                        location=final_location,
                        mode=session.get("mode", "surah"),
                        page_number=session.get("page_number"),
                        juz_number=session.get("juz_number"),
                        user_uuid=session.get("user_uuid"),
                        word_status_map=session.get("word_status_map", {}),
                        status="completed"
                    )
                    print(f"[SUPABASE] Session completed - location: {final_location}")
                except Exception as e:
                    print(f"[WARN] Failed to save session: {e}")

                await websocket.send_json({"type": "info", "message": "Recording stopped."})
                await websocket.close()
                break

            elif mtype == "heartbeat":
                await websocket.send_json({"type": "heartbeat_ack", "timestamp": time.time()})

            elif mtype == "pause":
                # Pause recitation - stop processing audio but keep session
                session["status"] = "paused"
                session["paused_at"] = time.time()
                current_ayah = session.get("current_ayah", 1)
                current_word = session.get("current_word", 1)
                current_location = f"{session.get('surah', 1)}:{current_ayah}:{current_word}"
                session["location"] = current_location
                
                print(f"⏸️ Session paused at {current_location}")
                
                # ✅ SAVE TO SUPABASE on pause (persist progress!)
                try:
                    wsm = session.get("word_status_map", {})
                    total_w = sum(len(words) for words in wsm.values()) if wsm else 0
                    matched_w = sum(1 for words in wsm.values() for s in words.values() if s == "correct") if wsm else 0
                    matched_pct = (matched_w / total_w * 100) if total_w > 0 else 0.0
                    
                    await supabase_client.save_session(
                        session_id=session["session_id"],
                        user_name=session.get("user_name", "anonymous"),
                        surah_id=session.get("surah", 1),
                        ayah=current_ayah,
                        matched=round(matched_pct, 1),
                        errors=0.0,
                        skipped=0.0,
                        position=current_word - 1,
                        location=current_location,
                        mode=session.get("mode", "surah"),
                        page_number=session.get("page_number"),
                        juz_number=session.get("juz_number"),
                        user_uuid=session.get("user_uuid"),
                        word_status_map=wsm,
                        status="paused"
                    )
                    print(f"💾 Session saved to Supabase on PAUSE: {current_location}")
                except Exception as e:
                    print(f"⚠️ Failed to save session on pause: {e}")
                
                await websocket.send_json({
                    "type": "paused",
                    "ayah": current_ayah,
                    "word": current_word,
                    "location": current_location,
                    "expected_ayah": session.get("expected_ayah", 1),
                    "message": "Recitation paused"
                })

            elif mtype == "resume":
                # Resume recitation from paused state (same WebSocket session)
                session["status"] = "active"
                paused_duration = time.time() - session.get("paused_at", time.time())
                print(f"▶️ Session resumed after {paused_duration:.1f}s pause")
                await websocket.send_json({
                    "type": "resumed",
                    "ayah": session.get("current_ayah", 1),
                    "word": session.get("current_word", 1),
                    "location": session.get("location", "1:1:1"),
                    "expected_ayah": session.get("expected_ayah", 1),
                    "word_status_map": session.get("word_status_map", {}),
                    "message": "Recitation resumed"
                })
            
            elif mtype == "continue":
                # Continue from previous session (different WebSocket connection)
                # Load session data from Redis
                continue_session_id = message.get("session_id")
                if not continue_session_id:
                    await websocket.send_json({
                        "type": "error",
                        "message": "session_id required for continue"
                    })
                    continue
                
                # Load from Redis
                saved_data = get_session_metadata(continue_session_id)
                if not saved_data:
                    # Try to load from Supabase
                    print(f"[CONTINUE] Session {continue_session_id} not in Redis, checking Supabase...")
                    await websocket.send_json({
                        "type": "error",
                        "message": f"Session {continue_session_id} not found"
                    })
                    continue
                
                print(f"[CONTINUE] Loading session {continue_session_id} from Redis...")
                
                # Restore session state
                session["session_id"] = continue_session_id
                session["surah"] = saved_data.get("surah", 36)
                session["current_ayah"] = saved_data.get("ayah", 1)
                session["current_word"] = saved_data.get("word", 1)
                session["location"] = saved_data.get("location", f"{session['surah']}:1:1")
                session["mode"] = saved_data.get("mode", "surah")
                session["page_number"] = saved_data.get("page_number")
                session["juz_number"] = saved_data.get("juz_number")
                session["word_status_map"] = saved_data.get("word_status_map", {})
                session["stats"] = saved_data.get("stats", {})
                session["user_id"] = saved_data.get("user_id", "anonymous")
                session["user_uuid"] = saved_data.get("user_uuid")
                session["status"] = "active"
                
                # Load Quran data
                quran_data = await load_quran_for_session(session["session_id"], session["surah"])
                session["verses"] = await text_aligner.get_surah_verses(session["surah"]) or []
                
                # Initialize word processor at correct position
                word_proc = WordProcessor(text_aligner)
                await word_proc.load_ayah_words(session["surah"], session["current_ayah"])
                word_processor_instances[session["session_id"]] = word_proc
                
                # Calculate stats from word_status_map
                total_words = 0
                matched_words = 0
                mismatched_words = 0
                for ayah_key, words in session["word_status_map"].items():
                    for word_idx, status in words.items():
                        total_words += 1
                        if status == "matched":
                            matched_words += 1
                        elif status in ["mismatched", "skipped"]:
                            mismatched_words += 1
                
                accuracy = (matched_words / total_words * 100) if total_words > 0 else 0
                
                print(f"[CONTINUE] Restored: location={session['location']}, words_read={total_words}, accuracy={accuracy:.1f}%")
                
                await websocket.send_json({
                    "type": "continued",
                    "session_id": continue_session_id,
                    "surah": session["surah"],
                    "ayah": session["current_ayah"],
                    "word": session["current_word"],
                    "location": session["location"],
                    "mode": session["mode"],
                    "page_number": session["page_number"],
                    "juz_number": session["juz_number"],
                    "word_status_map": session["word_status_map"],
                    "stats": {
                        "total_words_read": total_words,
                        "matched": matched_words,
                        "mismatched": mismatched_words,
                        "accuracy": accuracy
                    },
                    "message": f"Session continued from {session['location']}"
                })

            else:
                await websocket.send_json({"type": "error", "message": f"Unknown message type: {mtype}"})

    except WebSocketDisconnect:
        print("/ws/recite disconnected")
    except Exception as e:
        import traceback
        print(f"/ws/recite error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass

# ==============================================================================
# 📖 MUSHAF SLIDING PAGES HTTP API (Fast loading)
# ==============================================================================

@app.get("/api/mushaf/page/{page_number}")
async def get_mushaf_page_api(page_number: int):
    """
    HTTP API endpoint to get Mushaf page data (faster than WebSocket)
    For Tarteel-like sliding pages
    """
    if page_number < 1 or page_number > 604:
        return {"error": "Page number must be between 1 and 604"}
    
    page_data = await text_aligner.get_mushaf_page(page_number)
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
