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
from .page_tracker import page_tracker, SessionPageTracker
from .duration_tracker import get_or_create_tracker, remove_tracker, DurationLimitStatus


# ============================================================================
# TARTEEL-STYLE TIME TRACKER
# Track actual recitation time based on Voice Activity Detection (VAD)
# Only counts time when user is actively speaking, not idle time
# ============================================================================
class TarteelStyleTimeTracker:
    """
    Track recitation time ONLY when voice is detected.
    Similar to how Tarteel tracks time - accurate to actual speaking time.
    """
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.recite_time_seconds = 0.0
        self.silence_time_seconds = 0.0
        self.last_chunk_time = None
        self.started_at = time.time()
        
        # Stats
        self.voice_chunks = 0
        self.silence_chunks = 0
        self.total_chunks = 0
    
    def on_audio_chunk(self, has_voice: bool, chunk_duration: float = 1.0):
        """
        Called for each audio chunk processed.
        
        Args:
            has_voice: Result from VAD (Voice Activity Detection)
            chunk_duration: Duration of chunk in seconds
        """
        self.total_chunks += 1
        
        if has_voice:
            self.recite_time_seconds += chunk_duration
            self.voice_chunks += 1
        else:
            self.silence_time_seconds += chunk_duration
            self.silence_chunks += 1
        
        self.last_chunk_time = time.time()
    
    def get_recite_time(self) -> float:
        """Return recitation time in seconds (Tarteel style)"""
        return self.recite_time_seconds
    
    def get_stats(self) -> dict:
        """Return detailed statistics"""
        total_audio_time = self.recite_time_seconds + self.silence_time_seconds
        wall_time = time.time() - self.started_at
        
        return {
            "recite_time_seconds": round(self.recite_time_seconds, 2),
            "recite_time_minutes": round(self.recite_time_seconds / 60, 2),
            "silence_time_seconds": round(self.silence_time_seconds, 2),
            "total_audio_time": round(total_audio_time, 2),
            "wall_time_seconds": round(wall_time, 2),
            "voice_percentage": round(
                (self.recite_time_seconds / max(total_audio_time, 1)) * 100, 1
            ),
            "voice_chunks": self.voice_chunks,
            "silence_chunks": self.silence_chunks,
            "total_chunks": self.total_chunks
        }


# Dictionary to store time trackers per session
tarteel_time_trackers: Dict[str, TarteelStyleTimeTracker] = {}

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
    """Initialize services on startup"""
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
    
    # Load page tracker cache
    await page_tracker.load_cache()
    print("[OK] PageTracker cache loaded")
    
    # ✅ PRE-WARM: Load ALL 114 surahs into text_aligner cache (PARALLEL)
    # This makes ALL user requests INSTANT
    print("[CACHE] Pre-warming ALL 114 surahs in parallel...")
    
    async def warm_surah(surah_id):
        try:
            verses = await text_aligner.get_surah_verses(surah_id)
            return 1 if verses else 0
        except:
            return 0
    
    # Load in batches of 20 for faster parallel loading
    cached_count = 0
    batch_size = 20
    for i in range(0, 114, batch_size):
        batch = range(i + 1, min(i + batch_size + 1, 115))
        results = await asyncio.gather(*[warm_surah(s) for s in batch])
        cached_count += sum(results)
        print(f"  [CACHE] {min(i + batch_size, 114)}/114 surahs loaded...")
    
    print(f"[OK] {cached_count}/114 surahs cached in memory")
    
    print("=" * 60)


async def load_quran_for_session(session_id: str, surah: int) -> dict:
    """
    Initialize Redis -q and -r keys for session tracking.
    OPTIMIZED: Use text_aligner.cache (pre-warmed) instead of Supabase fetch.
    """
    key = f"{session_id}-q"
    
    # Check Redis cache first (untuk session yang sudah ada)
    if redis_client.is_available():
        try:
            existing = redis_client.client.get(key)
            if existing:
                cached_data = json.loads(existing)
                if cached_data:
                    first_key = next(iter(cached_data.keys()), None)
                    if first_key:
                        cached_surah = int(first_key.split(":")[0])
                        if cached_surah == surah:
                            return cached_data
        except:
            pass
    
    # ✅ OPTIMIZED: Get from text_aligner.cache (INSTANT - no Supabase!)
    if surah in text_aligner.cache:
        verses = text_aligner.cache[surah]
        simplified_data = {}
        
        for verse in verses:
            ayah_num = verse.get("number", 1)
            words = verse.get("words", [])
            for word_idx, word_text in enumerate(words):
                location = f"{surah}:{ayah_num}:{word_idx + 1}"
                simplified_data[location] = {"text": word_text}
        
        # Save to Redis -q and initialize -r
        if redis_client.is_available() and simplified_data:
            try:
                redis_client.client.set(key, json.dumps(simplified_data, ensure_ascii=False), ex=86400)
                init_recitation_status(session_id, simplified_data)
            except:
                pass
        
        return simplified_data
    
    return {}


def init_recitation_status(session_id: str, quran_data: dict) -> bool:
    """
    Initialize recitation status for all words in session.
    Key: {session_id}-r (Redis String with JSON)
    
    Status codes:
    - 0 = belum dibaca (unread/pending)
    - 1 = salah (mismatched/wrong)
    - 2 = hampir benar (close/almost)
    - 3 = benar (matched/correct)
    
    Example: {"114:1:1": 0, "114:1:2": 0, ...}
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-r"
    
    # Check if already exists
    if redis_client.client.exists(key):
        print(f"[RECITE] Status already exists: {key}")
        return True
    
    # Initialize all words with status 0 (unread)
    status_data = {location: 0 for location in quran_data.keys()}
    
    redis_client.client.set(key, json.dumps(status_data, ensure_ascii=False), ex=86400 * 7)
    print(f"[RECITE] Initialized {len(status_data)} words with status 0 in {key}")
    
    return True


def update_recitation_status(session_id: str, location: str, status_code: int) -> bool:
    """
    Update recitation status for a single word.
    
    Status codes:
    - 0 = belum dibaca (unread)
    - 1 = salah (mismatched)
    - 2 = hampir benar (close)
    - 3 = benar (matched)
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-r"
    
    # Get current data
    existing = redis_client.client.get(key)
    if existing:
        status_data = json.loads(existing)
        status_data[location] = status_code
        redis_client.client.set(key, json.dumps(status_data, ensure_ascii=False), ex=86400 * 7)
        return True
    
    return False


def get_recitation_status(session_id: str) -> dict:
    """
    Get all recitation statuses for session.
    Returns: {"114:1:1": 3, "114:1:2": 0, ...}
    """
    if not redis_client.is_available():
        return {}
    
    key = f"{session_id}-r"
    data = redis_client.client.get(key)
    
    if data:
        return json.loads(data)
    return {}


def status_string_to_code(status_str: str) -> int:
    """Convert status string to numeric code"""
    mapping = {
        "matched": 3, "correct": 3,
        "close": 2, "almost": 2,
        "mismatched": 1, "incorrect": 1, "wrong": 1,
        "pending": 0, "unread": 0, "skipped": 1, "processing": 0
    }
    return mapping.get(status_str.lower(), 0)


def status_code_to_string(code: int) -> str:
    """Convert numeric code to status string"""
    mapping = {0: "pending", 1: "mismatched", 2: "close", 3: "matched"}
    return mapping.get(code, "pending")


# # ==============================================================================
# # 🔍 SURAH MISMATCH DETECTION
# # ==============================================================================

# # Common surahs to check for mismatch (short surahs that users often read)
# COMMON_SURAH_IDS = [1, 112, 113, 114, 36, 67, 78, 55, 56, 2, 3, 18]

# async def detect_surah_from_transcript(transcript: str, current_surah: int, text_aligner) -> dict:
#     """
#     Detect which surah a transcript might belong to when similarity is low.
    
#     Args:
#         transcript: The transcribed text
#         current_surah: The surah that was configured for this session
#         text_aligner: TextAlignment instance for similarity calculation
        
#     Returns:
#         dict with {detected_surah, detected_ayah, similarity, is_mismatch}
#     """
#     if not transcript or len(transcript.strip()) < 5:
#         return {"is_mismatch": False}
    
#     best_match = {
#         "detected_surah": current_surah,
#         "detected_ayah": 1,
#         "similarity": 0.0,
#         "surah_name": None,
#         "is_mismatch": False
#     }
    
#     # Check against common surahs (excluding current)
#     surahs_to_check = [s for s in COMMON_SURAH_IDS if s != current_surah]
    
#     for surah_id in surahs_to_check:
#         try:
#             verses = await text_aligner.get_surah_verses(surah_id)
#             if not verses:
#                 continue
            
#             # Check first 10 ayahs of each surah (performance optimization)
#             for verse in verses[:10]:
#                 ayah_num = verse.get("ayah", verse.get("verse_number", 1))
#                 ref_text = verse.get("text", "")
                
#                 if not ref_text:
#                     continue
                
#                 similarity = text_aligner.calculate_similarity(transcript, ref_text)
                
#                 if similarity > best_match["similarity"]:
#                     best_match["detected_surah"] = surah_id
#                     best_match["detected_ayah"] = ayah_num
#                     best_match["similarity"] = similarity
#                     best_match["surah_name"] = verse.get("surah_name", f"Surah {surah_id}")
                    
#         except Exception as e:
#             print(f"⚠️ Error checking surah {surah_id}: {e}")
#             continue
    
#     # Consider it a mismatch if we found a better match in another surah
#     if best_match["detected_surah"] != current_surah and best_match["similarity"] >= 0.40:
#         best_match["is_mismatch"] = True
    
#     return best_match


def recitation_to_word_status_map(session_id: str) -> dict:
    """
    Convert {session_id}-r format to word_status_map format for Supabase compatibility.
    
    Input (-r format): {"114:1:1": 3, "114:1:2": 0, ...}
    Output (old format): {"1": {"0": "matched", "1": "pending", ...}, "2": {...}}
    """
    recitation_data = get_recitation_status(session_id)
    print(f"[DEBUG recitation_to_wsm] Got {len(recitation_data)} entries from -r")
    if not recitation_data:
        return {}
    
    word_status_map = {}
    recited_count = 0
    for location, status_code in recitation_data.items():
        parts = location.split(":")
        if len(parts) == 3:
            ayah = parts[1]  # Keep as string for JSON compatibility
            word_idx = str(int(parts[2]) - 1)  # Convert 1-based to 0-based
            
            if ayah not in word_status_map:
                word_status_map[ayah] = {}
            
            # Only include words that have been recited (status > 0)
            status_int = int(status_code) if isinstance(status_code, str) else status_code
            if status_int > 0:
                word_status_map[ayah][word_idx] = status_code_to_string(status_int)
                recited_count += 1
    
    print(f"[DEBUG recitation_to_wsm] Converted {recited_count} recited words to wsm")
    return word_status_map


def word_status_map_to_recitation(session_id: str, surah: int, word_status_map: dict) -> bool:
    """
    Convert word_status_map (from Supabase) back to {session_id}-r format.
    Used when restoring session from Supabase.
    
    Input (old format): {"1": {"0": "matched", "1": "close", ...}, "2": {...}}
    Output (-r format): {"114:1:1": 3, "114:1:2": 2, ...}
    """
    if not redis_client.is_available() or not word_status_map:
        return False
    
    key = f"{session_id}-r"
    
    # Build recitation data from word_status_map
    recitation_data = {}
    for ayah_str, words in word_status_map.items():
        for word_idx_str, status_str in words.items():
            # Convert to location format (1-based word index)
            location = f"{surah}:{ayah_str}:{int(word_idx_str) + 1}"
            recitation_data[location] = status_string_to_code(status_str)
    
    if recitation_data:
        redis_client.client.set(key, json.dumps(recitation_data, ensure_ascii=False), ex=86400 * 7)
        print(f"[RESTORE] Restored {len(recitation_data)} word statuses to {key}")
        return True
    
    return False


def calculate_stats_from_recitation(session_id: str) -> dict:
    """
    Calculate statistics from {session_id}-r data.
    
    Returns: {"total": 20, "matched": 15, "mismatched": 3, "close": 2, "accuracy": 75.0}
    """
    recitation_data = get_recitation_status(session_id)
    if not recitation_data:
        return {"total": 0, "matched": 0, "mismatched": 0, "close": 0, "accuracy": 0.0}
    
    total = 0
    matched = 0
    mismatched = 0
    close = 0
    
    for status_code in recitation_data.values():
        if status_code > 0:  # Only count recited words
            total += 1
            if status_code == 3:
                matched += 1
            elif status_code == 2:
                close += 1
            elif status_code == 1:
                mismatched += 1
    
    accuracy = (matched / total * 100) if total > 0 else 0.0
    
    return {
        "total": total,
        "matched": matched,
        "mismatched": mismatched,
        "close": close,
        "accuracy": round(accuracy, 1)
    }


def save_session_metadata(session_id: str, data: dict):
    """
    Save session metadata to Redis Hash (SIMPLIFIED)
    Key: {session_id}-s
    
    Only essential fields:
    - surah, location, mode, user_uuid, user_name, status, created_at, updated_at
    
    REMOVED: stats, user_id, word, word_status_map, juz_number, user_email, ayah, page_number
    (word_status_map moved to {session_id}-r)
    """
    if not redis_client.is_available():
        return False
    
    key = f"{session_id}-s"
    
    # Only keep essential fields
    essential_fields = ["surah", "location", "mode", "user_uuid", "user_name", "status", "created_at"]
    mapping = {"updated_at": str(time.time())}
    
    for field in essential_fields:
        if field in data:
            v = data[field]
            mapping[field] = str(v) if v is not None else ""
    
    redis_client.client.hset(key, mapping=mapping)
    redis_client.client.expire(key, 86400 * 7)  # 7 days TTL
    print(f"[REDIS] Session metadata saved: {key}")
    return True


def get_session_metadata(session_id: str) -> dict:
    """
    Get session metadata from Redis Hash (SIMPLIFIED)
    """
    if not redis_client.is_available():
        return {}
    
    key = f"{session_id}-s"
    data = redis_client.client.hgetall(key)
    if not data:
        return {}
    
    result = {}
    for k, v in data.items():
        if v == "":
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


def update_word_status(session_id: str, surah: int, ayah: int, word_index: int, status: str):
    """
    Update single word status in Redis -r hash
    NEW FORMAT: Uses {session_id}-r with location keys
    
    Status codes: 0=unread, 1=mismatched, 2=close, 3=matched
    """
    if not redis_client.is_available():
        return False
    
    # Build location key
    location = f"{surah}:{ayah}:{word_index + 1}"  # word_index is 0-based, location is 1-based
    
    # Convert status string to code
    status_code = status_string_to_code(status)
    
    # Update in -r hash
    return update_recitation_status(session_id, location, status_code)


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
        chunk_duration = 1.5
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
        chunk_duration = 1.5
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
        
        # ✅ Calculate accuracy metrics from -r data
        wsm = recitation_to_word_status_map(session_id)
        stats = calculate_stats_from_recitation(session_id)
        
        summary = {
            "type": "summary",
            "matched": stats.get("accuracy", 0.0),
            "errors": 0.0,  # Can be calculated if needed
            "skipped": 0.0,  # Can be calculated if needed
            "total_words": stats.get("total", 0),
            "matched_words": stats.get("matched", 0),
            "error_words": stats.get("mismatched", 0),
            "close_words": stats.get("close", 0)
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
            word_status_map=wsm,  # NEW: From -r data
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
        # ⚡ OPTIMIZED FOR LOW LATENCY + HIGH ACCURACY
        "window_size": 2,
        "min_confidence": 0.55,  # ⬆️ From 0.30 → 0.55 (higher accuracy)
        "confirmation_buffer": {},
        "confirmation_threshold": 1,  # ⬇️ From 2 → 1 (instant confirm)
        "tie_margin": 0.05,
        "processing_delay": 0.0,  # ⬇️ From 0.8 → 0.0 (no artificial delay)
        "stuck_count": 0,
        "stuck_threshold": 2,
        "pending_queue": [],
        "pending_cooldown": {},
        "silence_since": None,
        "hold_duration": 1.0,  # ⚡ FAST: 1s hold (was 3s) untuk emit lebih cepat
        "buffer_duration": 0.0,
    }

    sample_rate = 16000
    chunk_duration = 0.8  # ⚡ FAST: 0.8s untuk feedback lebih cepat (was 1.5s)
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
        
        # Get max ayah to prevent expected_ayah from exceeding surah length
        max_ayah = len(session.get("verses", [])) or 999
        
        if detected_ayah == expected:
            # 🟩 Correct sequence
            tartib[detected_ayah] = "correct"
            session["expected_ayah"] = min(detected_ayah + 1, max_ayah)  # Cap at max ayah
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
                session["expected_ayah"] = min(detected_ayah + 1, max_ayah)  # Cap at max ayah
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

        queue_min_duration = session.get("queue_min_duration", 0.5)
        if buffer_duration < queue_min_duration:
            return

        if buffer_samples < required_samples:
            return

        max_chunk_seconds = session.get("max_chunk_duration", 3.0)
        max_chunk_seconds = min(max_chunk_seconds, session.get("max_buffer_duration", 3.0))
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
        
        # ⏱️ TARTEEL-STYLE TIME TRACKING: Track actual recite time based on VAD
        chunk_duration_secs = len(audio_chunk) / sample_rate
        if session.get("session_id") in tarteel_time_trackers:
            tarteel_time_trackers[session["session_id"]].on_audio_chunk(has_speech, chunk_duration_secs)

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
                similarity = word_result.get("similarity", 0.0)
                
                # ⚠️ MINIMUM SIMILARITY THRESHOLD
                # Jangan update word status jika similarity terlalu rendah (noise/tidak jelas)
                # Threshold: 0.3 untuk mismatched, 0.5 untuk close/matched
                MIN_SIMILARITY_THRESHOLD = 0.30
                
                if similarity < MIN_SIMILARITY_THRESHOLD and word_status == "mismatched":
                    # Skip - similarity terlalu rendah, kemungkinan noise bukan kata yang dibaca
                    print(f"⏭️ Skipping word {word_idx+1} - similarity {similarity:.2f} < {MIN_SIMILARITY_THRESHOLD} (noise)")
                    continue
                
                # 💾 SAVE TO REDIS -r: Update word status immediately
                update_word_status(
                    session["session_id"],
                    session["surah"],  # NEW: Pass surah for location key
                    word_ayah,
                    word_idx,
                    word_status
                )
                
                # Update current word position
                session["current_word"] = word_idx + 1
                session["current_ayah"] = word_ayah
                
                # 📄 PAGE TRACKING: Update page when ayah changes
                if session.get("page_tracker"):
                    session["page_tracker"].on_location_change(session["surah"], word_ayah)
                
                # ✅ Update location in Redis
                update_session_location(
                    session["session_id"],
                    session["surah"],
                    word_ayah,
                    word_idx + 1,
                    position=word_idx  # position is 0-indexed
                )
                
                # ✅ Track progress in memory (NO auto-save to Supabase during recording)
                total_words_processed = session.get("total_words_processed", 0) + 1
                session["total_words_processed"] = total_words_processed
                # Update location in memory only
                session["location"] = f"{session['surah']}:{word_ayah}:{word_idx + 1}"
                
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
                
                # ✅ Update progress in MEMORY only (no Supabase save during recording)
                session["location"] = f"{session['surah']}:{next_ayah}:1"
                session["current_ayah"] = next_ayah
                session["current_word"] = 1
                
                # Kirim notifikasi ayah complete ke frontend
                await websocket.send_json({
                    "type": "ayah_complete",
                    "surah": session["surah"],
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
        max_ayah = len(session["verses"]) if session["verses"] else 999
        expected = min(session.get("expected_ayah", 1), max_ayah)  # Cap at max ayah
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
            
            # 🎯 IMPROVED: Use word-level similarity instead of full-text comparison
            sim_result = text_aligner.calculate_ayah_similarity(transcription, ref_text)
            score = sim_result["score"]
            match_method = sim_result["method"]
            matched_word = sim_result.get("matched_word", "")
            
            # Debug output with more info
            if matched_word:
                print(f"  Ayah {ayah_num}: similarity = {score:.2f} ({match_method}, matched: '{matched_word}')")
            else:
                print(f"  Ayah {ayah_num}: similarity = {score:.2f} ({match_method})")
            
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
        
        max_leap = session.get("max_leap", 2)  # ⬇️ Reduced from 3 to 2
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
        
        # 🛡️ WORD MATCH CHECK: Harus ada minimal 1 word "close" atau "correct" sebelum pindah ayah
        has_word_match = any(w.get("status") in ["correct", "close"] for w in best_words)
        
        if jump > 0 and not has_word_match:
            # Tidak ada word match, jangan pindah ayah
            print(f"🛡️ No word match found, staying at expected ayah {expected} (jump={jump} blocked)")
            if expected_score is not None and expected_score >= 0.20:
                best_ayah = expected
                best_score = expected_score
                best_words = expected_words
                acc = text_aligner.calculate_accuracy(best_words)
                matched_pct = acc.get("matched", 0.0)
            else:
                consume_buffer(max(1, min(slice_end // 3, int(sample_rate * 0.8))))
                return
        
        # 🛡️ CONFIRMATION BUFFER: Require multiple detections to prevent false jumps
        confirmation_buffer = session.get("confirmation_buffer", {})
        confirmation_threshold = session.get("confirmation_threshold", 1)  # ⚡ Default 1 for instant
        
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
                    max_ayah_stuck = len(session.get("verses", [])) or 999
                    new_expected = min(best_ayah + 1, max_ayah_stuck)
                    print(f"🔄 STUCK! Resetting expected_ayah to {new_expected}")
                    session["expected_ayah"] = new_expected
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

        # NOTE: This is for AYAH DETECTION (similarity-based), NOT word-by-word progress
        # For actual position, use word_proc.current_ayah instead
        session["detected_ayah"] = best_ayah  # Renamed to avoid confusion
        session["current_ayah"] = best_ayah  # Keep for backward compat, but prefer word_proc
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
                # ✅ USE SESSION_ID FROM MESSAGE IF PROVIDED (for resume)
                if message.get("session_id"):
                    session["session_id"] = message.get("session_id")
                    print(f"[RESUME] Using existing session_id: {session['session_id']}")
                else:
                    print(f"[NEW] Using generated session_id: {session['session_id']}")
                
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
                
                # USER INFO - Use data from message directly (no Supabase fetch for speed)
                session["user_uuid"] = message.get("user_uuid")
                session["user_email"] = message.get("user_email", "")
                # ✅ OPTIMIZED: Use user_name from message or default (skip Supabase fetch)
                session["user_name"] = message.get("user_name") or message.get("user_email", "").split("@")[0] or "anonymous"
                session["user_id"] = session["user_name"]
                
                # =====================================================
                # 🚦 RATE LIMIT CHECK (DISABLED FOR TESTING)
                # =====================================================
                is_resume = bool(message.get("session_id"))
                rate_limit_info = None
                
                # # COMMENTED OUT FOR TESTING - Rate limit disabled
                # if session["user_uuid"] and not is_resume:
                #     # Check rate limit for new sessions only
                #     rate_check = redis_client.check_rate_limit(session["user_uuid"], "sessions")
                #     rate_limit_info = rate_check
                #     
                #     if not rate_check.get("allowed", True):
                #         # Rate limit exceeded - send error and don't start session
                #         reset_hours = rate_check.get("reset_in_seconds", 0) // 3600
                #         reset_mins = (rate_check.get("reset_in_seconds", 0) % 3600) // 60
                #         
                #         await websocket.send_json({
                #             "type": "error",
                #             "code": "RATE_LIMIT_EXCEEDED",
                #             "message": f"Batas harian tercapai ({rate_check.get('limit', 3)} sesi/hari)",
                #             "rate_limit": {
                #                 "current": rate_check.get("current", 0),
                #                 "limit": rate_check.get("limit", 3),
                #                 "remaining": 0,
                #                 "reset_in_seconds": rate_check.get("reset_in_seconds", 0),
                #                 "reset_in_hours": reset_hours,
                #                 "reset_in_minutes": reset_mins,
                #                 "plan": rate_check.get("plan", "free")
                #             }
                #         })
                #         print(f"[RATE_LIMIT] User {session['user_uuid']} exceeded daily limit ({rate_check.get('current')}/{rate_check.get('limit')})")
                #         continue  # Skip this message, wait for next
                #     
                #     # Increment session counter for new session
                #     redis_client.increment_rate_limit(session["user_uuid"], "sessions")
                #     print(f"[RATE_LIMIT] User {session['user_uuid']}: {rate_check.get('current', 0)+1}/{rate_check.get('limit')} sessions today")
                # elif is_resume:
                #     # For resume, just get the current status without incrementing
                #     if session["user_uuid"]:
                #         rate_limit_info = redis_client.check_rate_limit(session["user_uuid"], "sessions")
                #         print(f"[RATE_LIMIT] Resume session - {rate_limit_info.get('current', 0)}/{rate_limit_info.get('limit')} sessions today")
                
                # Store rate limit info in session for later use
                session["rate_limit"] = rate_limit_info
                
                # ✅ OPTIMIZED: Load Quran data in BACKGROUND (non-blocking)
                # text_aligner.cache sudah di-warm saat startup, jadi ini untuk Redis saja
                asyncio.create_task(load_quran_for_session(session["session_id"], session["surah"]))
                print(f"[QURAN] Loading surah {session['surah']} in background...")
                
                # ✅ CHECK: Apakah ada session sebelumnya untuk user+surah ini?
                # Jika ada, RESTORE dari -r (recitation status) - TIDAK RESET
                existing_session = get_session_metadata(session["session_id"])
                existing_surah = int(existing_session.get("surah", 0)) if existing_session else 0
                print(f"[DEBUG] Session ID: {session['session_id']}")
                print(f"[DEBUG] Requested surah: {session['surah']}, Existing surah: {existing_surah}")
                print(f"[DEBUG] Existing session data: {bool(existing_session)}")
                
                if existing_session and existing_surah == session["surah"]:
                    # Session sudah ada untuk surah ini, restore dari -r
                    recitation_data = get_recitation_status(session["session_id"])
                    
                    # ✅ Jika -r tidak ada di Redis, coba restore dari Supabase
                    if not recitation_data:
                        print(f"[RESTORE] -r not in Redis, trying Supabase...")
                        try:
                            supabase_session = await supabase_client.get_session(session["session_id"])
                            if supabase_session and supabase_session.get("word_status_map"):
                                wsm = supabase_session.get("word_status_map")
                                # Jika wsm adalah string, parse ke dict
                                if isinstance(wsm, str):
                                    wsm = json.loads(wsm)
                                # Restore ke -r format
                                word_status_map_to_recitation(session["session_id"], session["surah"], wsm)
                                recitation_data = get_recitation_status(session["session_id"])
                                print(f"[RESTORE] Loaded word_status_map from Supabase")
                                
                                # Juga restore location dari Supabase
                                if supabase_session.get("location"):
                                    session["location"] = supabase_session.get("location")
                        except Exception as e:
                            print(f"[WARN] Failed to restore from Supabase: {e}")
                    
                    # Parse location untuk restore position
                    location = existing_session.get("location", session["location"])
                    session["location"] = location
                    
                    # Extract ayah/word dari location
                    loc_parts = location.split(":")
                    if len(loc_parts) >= 3:
                        session["current_ayah"] = int(loc_parts[1])
                        session["current_word"] = int(loc_parts[2])
                    
                    recited_count = sum(1 for v in recitation_data.values() if v > 0) if recitation_data else 0
                    print(f"[RESTORE] Session {session['session_id']} restored:")
                    print(f"          - Surah: {session['surah']}")
                    print(f"          - Location: {session['location']}")
                    print(f"          - current_ayah: {session['current_ayah']}, current_word: {session['current_word']}")
                    print(f"          - Recitation status: {recited_count} words recited")
                else:
                    # Session baru atau surah berbeda
                    if existing_session and existing_surah != session["surah"]:
                        print(f"[RESET] Surah changed from {existing_surah} to {session['surah']} - clearing -r")
                        # Delete old -r data
                        if redis_client.is_available():
                            redis_client.client.delete(f"{session['session_id']}-r")
                    
                    print(f"[NEW] Session {session['session_id']} created fresh for surah {session['surah']}")
                
                # 💾 SAVE SESSION METADATA ke Redis (SIMPLIFIED - only essential fields)
                # Key: {session_id}-s
                # REMOVED: stats, user_id, word, word_status_map, juz_number, user_email, ayah, page_number
                save_session_metadata(session["session_id"], {
                    "surah": session["surah"],
                    "location": session["location"],
                    "mode": session["mode"],
                    "user_uuid": session["user_uuid"],
                    "user_name": session["user_name"],
                    "status": "active",
                    "created_at": existing_session.get("created_at", time.time()) if existing_session else time.time(),
                })
                
                # ✅ NO SAVE to Supabase on session start - will save only at END (PAUSE/STOP/DISCONNECT)
                print(f"[SESSION] {session['session_id']} initialized - mode: {session['mode']}, location: {session['location']}")
                
                # 📝 Initialize word processor for per-word processing
                # ✅ Load from current_ayah (bukan selalu 1) untuk resume session
                word_proc = WordProcessor(text_aligner)
                start_ayah = session["current_ayah"]
                start_word = session["current_word"] - 1  # 0-indexed
                await word_proc.load_ayah_words(session["surah"], start_ayah)
                
                # Set word position jika resume dari tengah ayah
                if start_word > 0:
                    word_proc.current_word_index = start_word
                    
                word_processor_instances[session["session_id"]] = word_proc
                print(f"[WordProcessor] Initialized at ayah {start_ayah}, word {start_word + 1}")
                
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
                # ⚡ OPTIMIZED FOR LOW LATENCY + HIGH ACCURACY
                session["window_size"] = int(message.get("window_size", 2))  # Default: 1 ayah (like Tarteel)
                session["min_confidence"] = float(message.get("min_confidence", 0.55))  # ⬆️ 55% for accuracy
                session["confirmation_threshold"] = int(message.get("confirmation_threshold", 1))  # ⬇️ 1 = instant
                session["tie_margin"] = float(message.get("tie_margin", 0.05))  # 5% prefer expected ayah
                session["processing_delay"] = float(message.get("processing_delay", 0.0))  # ⬇️ 0 = no delay
                session["stuck_threshold"] = int(message.get("stuck_threshold", 5))  # Max stuck before reset
                session["queue_min_duration"] = float(message.get("queue_min_duration", 0.3))  # ⚡ FAST: 0.3s (was 0.5s)
                session["max_buffer_duration"] = float(message.get("max_buffer_duration", 2.0))  # ⚡ FAST: 2s (was 3s)
                session["max_chunk_duration"] = float(message.get("max_chunk_duration", 0.8))  # ⚡ FAST: 0.8s (was 1.5s)
                session["alignment_patience"] = int(message.get("alignment_patience", 3))
                session["alignment_delta"] = float(message.get("alignment_delta", 0.05))
                session["leap_margin"] = float(message.get("leap_margin", 0.06))
                session["success_overlap"] = float(message.get("success_overlap", 0.5))
                session["max_leap"] = int(message.get("max_leap", 2))  # ⬇️ Reduced from 3 to 2
                session["max_backtrack"] = int(message.get("max_backtrack", 1))
                session["leap_confidence"] = float(message.get("leap_confidence", session["min_confidence"] + 0.12))
                session["leap_delta"] = float(message.get("leap_delta", 0.08))
                session["backtrack_confidence"] = float(message.get("backtrack_confidence", session["min_confidence"] + 0.1))
                session["cooldown_window"] = float(message.get("cooldown_window", 1.5))  # ⚡ FAST: 1.5s (was 2.5s)
                session["hold_duration"] = float(message.get("hold_duration", 1.0))  # ⚡ FAST: 1s (was 3s)
                session["base_min_confidence"] = session["min_confidence"]
                session["dynamic_min_confidence"] = session["min_confidence"]
                session["buffer_duration"] = 0.0
                
                # 🎙️ Audio quality and Tajweed configuration
                # ⚡ Audio enhancement ENABLED by default (required for low volume audio)
                # Tajweed/Makharij DISABLED karena frontend tidak pakai
                session["enable_audio_enhancement"] = bool(message.get("enable_audio_enhancement", True))  # ✅ PENTING untuk normalize volume
                session["enable_tajweed_analysis"] = bool(message.get("enable_tajweed_analysis", False))  # Frontend tidak pakai
                session["enable_makharij_analysis"] = bool(message.get("enable_makharij_analysis", False))  # Frontend tidak pakai
                session["audio_quality_alerts"] = bool(message.get("audio_quality_alerts", False))  # Frontend tidak pakai
                
                # ⏱️ Initialize trackers (time, page, duration)
                tarteel_time_trackers[session["session_id"]] = TarteelStyleTimeTracker(session["session_id"])
                session["page_tracker"] = SessionPageTracker(session["session_id"], page_tracker)
                session["page_tracker"].on_location_change(session["surah"], session["current_ayah"])
                user_plan = "free"
                session["duration_tracker"] = get_or_create_tracker(session["session_id"], user_plan)
                
                # ✅ Single log line for session start (fast)
                print(f"🚀 Session {session['session_id']}: Surah {session['surah']}, Ayah {session['current_ayah']}, Page {session['page_tracker'].start_page}")
                
                # ✅ Get word colors from -r for frontend
                wsm = recitation_to_word_status_map(session["session_id"])
                stats = calculate_stats_from_recitation(session["session_id"])
                
                # Build rate limit response
                rate_limit_response = None
                if session.get("rate_limit"):
                    rl = session["rate_limit"]
                    rate_limit_response = {
                        "current": rl.get("current", 0),
                        "limit": rl.get("limit", 999999),
                        "remaining": rl.get("remaining", 999999),
                        "reset_in_seconds": rl.get("reset_in_seconds", 0),
                        "plan": rl.get("plan", "free")
                    }
                
                # Build duration limit response
                duration_response = None
                if session.get("duration_tracker"):
                    dt = session["duration_tracker"]
                    duration_response = {
                        "max_seconds": dt.max_duration_seconds,
                        "max_minutes": dt.max_duration_seconds // 60,
                        "is_unlimited": dt.user_plan == "premium",
                        "plan": dt.user_plan
                    }
                
                # Build page tracking response
                page_response = None
                if session.get("page_tracker"):
                    pt = session["page_tracker"]
                    page_response = {
                        "start_page": pt.start_page,
                        "current_page": pt.current_page
                    }
                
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
                    "word_status_map": wsm,  # ✅ From -r data
                    "stats": stats,  # ✅ Calculate from -r
                    "rate_limit": rate_limit_response,  # ✅ Rate limit info
                    "duration_limit": duration_response,  # ✅ Duration limit info
                    "page_tracking": page_response,  # ✅ Page tracking info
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
                max_buffer_samples = int(sample_rate * session.get("max_buffer_duration", 3.0))
                if len(session["audio_buffer"]) > max_buffer_samples:
                    session["audio_buffer"] = session["audio_buffer"][-max_buffer_samples:]
                session["buffer_duration"] = len(session["audio_buffer"]) / sample_rate
                
                # ⏳ DURATION LIMIT CHECK (DISABLED FOR TESTING)
                # # COMMENTED OUT FOR TESTING - Duration limit disabled
                # if session.get("duration_tracker"):
                #     dt = session["duration_tracker"]
                #     duration_status = dt.check_status()
                #     
                #     # Send warning when 3 minutes remaining (only once)
                #     if dt.should_send_warning():
                #         await websocket.send_json({
                #             "type": "duration_warning",
                #             "remaining_seconds": duration_status["remaining_seconds"],
                #             "remaining_formatted": duration_status["remaining_formatted"],
                #             "message": f"Sisa waktu {duration_status['remaining_formatted']}"
                #         })
                #         print(f"⚠️ Duration warning sent - {duration_status['remaining_formatted']} remaining")
                #     
                #     # Auto-pause when limit exceeded (free users only)
                #     if dt.is_limit_exceeded() and not dt.user_plan == "premium":
                #         await websocket.send_json({
                #             "type": "duration_limit",
                #             "message": "Batas waktu 15 menit tercapai",
                #             "elapsed_seconds": duration_status["elapsed_seconds"],
                #             "elapsed_formatted": duration_status["elapsed_formatted"]
                #         })
                #         print(f"🛑 Duration limit reached - Auto-pausing session")
                #         # Trigger auto-pause (same as pause command)
                #         session["auto_paused"] = True
                #         continue  # Skip processing, wait for upgrade or end
                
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
                
                # Save to Supabase with -r data
                try:
                    wsm = recitation_to_word_status_map(session["session_id"])
                    stats = calculate_stats_from_recitation(session["session_id"])
                    
                    # ⏱️ GET TIME TRACKING STATS
                    time_stats = {}
                    recite_time_seconds = 0
                    if session.get("session_id") in tarteel_time_trackers:
                        tracker = tarteel_time_trackers[session["session_id"]]
                        recite_time_seconds = tracker.get_recite_time()
                        time_stats = tracker.get_stats()
                        print(f"⏱️ Session time: {time_stats['recite_time_minutes']:.2f} min recite, {time_stats['voice_percentage']:.1f}% voice")
                        # Cleanup tracker
                        del tarteel_time_trackers[session["session_id"]]
                    
                    # 📄 GET PAGE TRACKING STATS
                    page_stats = {}
                    start_page = None
                    end_page = None
                    pages_read = 0
                    if session.get("page_tracker"):
                        pt = session["page_tracker"]
                        page_stats = pt.get_stats()
                        start_page = page_stats.get("start_page")
                        end_page = page_stats.get("end_page")
                        pages_read = page_stats.get("pages_read", 0)
                        print(f"📄 Page tracking: {start_page} → {end_page} ({pages_read} pages)")
                    
                    # ⏳ CLEANUP DURATION TRACKER
                    if session.get("session_id"):
                        remove_tracker(session["session_id"])
                    
                    await supabase_client.save_session(
                        session_id=session.get("session_id", f"{int(time.time())}"),
                        user_name=session.get("user_name", "anonymous"),
                        surah_id=session.get("surah", 36),
                        ayah=ayah_number,
                        matched=stats.get("accuracy", 0.0),
                        errors=0.0,
                        skipped=0.0,
                        position=final_word - 1,
                        location=final_location,
                        mode=session.get("mode", "surah"),
                        page_number=session.get("page_number"),
                        juz_number=session.get("juz_number"),
                        user_uuid=session.get("user_uuid"),
                        word_status_map=wsm,  # NEW: From -r data
                        status="completed",
                        recite_time_seconds=recite_time_seconds,  # ⏱️ NEW: Tarteel-style time
                        time_stats=time_stats,  # ⏱️ NEW: Detailed time stats
                        start_page=start_page,  # 📄 NEW: Page tracking
                        end_page=end_page,  # 📄 NEW: Page tracking
                        pages_read=pages_read  # 📄 NEW: Page tracking
                    )
                    print(f"[SUPABASE] Session completed - location: {final_location}, pages: {start_page}→{end_page} ({pages_read})")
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
                
                # FIX: Use word_proc position (actual progress) instead of session (ayah detection)
                word_proc = word_processor_instances.get(session.get("session_id"))
                if word_proc:
                    # Use word processor's ACTUAL position
                    current_ayah = word_proc.current_ayah
                    current_word = word_proc.current_word_index + 1  # 1-indexed for storage
                    print(f"📍 Using word_proc position: ayah={current_ayah}, word={current_word}")
                else:
                    # Fallback to session (might be inaccurate due to ayah detection)
                    current_ayah = session.get("current_ayah", 1)
                    current_word = session.get("current_word", 1)
                    print(f"⚠️ word_proc not found, using session position")
                
                current_location = f"{session.get('surah', 1)}:{current_ayah}:{current_word}"
                session["location"] = current_location
                session["current_ayah"] = current_ayah  # Sync session with word_proc
                session["current_word"] = current_word
                
                print(f"⏸️ Session paused at {current_location}")
                
                # ✅ SAVE TO SUPABASE on pause (persist progress!) - Use -r data
                try:
                    wsm = recitation_to_word_status_map(session["session_id"])
                    stats = calculate_stats_from_recitation(session["session_id"])
                    
                    # ⏱️ GET TIME TRACKING STATS (don't delete tracker on pause, just get stats)
                    time_stats = {}
                    recite_time_seconds = 0
                    if session.get("session_id") in tarteel_time_trackers:
                        tracker = tarteel_time_trackers[session["session_id"]]
                        recite_time_seconds = tracker.get_recite_time()
                        time_stats = tracker.get_stats()
                        print(f"⏱️ Pause time: {time_stats['recite_time_minutes']:.2f} min recite, {time_stats['voice_percentage']:.1f}% voice")
                    
                    # 📄 GET PAGE TRACKING STATS for pause
                    start_page = None
                    end_page = None
                    pages_read = 0
                    if session.get("page_tracker"):
                        pt = session["page_tracker"]
                        page_stats = pt.get_stats()
                        start_page = page_stats.get("start_page")
                        end_page = page_stats.get("end_page")
                        pages_read = page_stats.get("pages_read", 0)
                    
                    await supabase_client.save_session(
                        session_id=session["session_id"],
                        user_name=session.get("user_name", "anonymous"),
                        surah_id=session.get("surah", 1),
                        ayah=current_ayah,
                        matched=stats.get("accuracy", 0.0),
                        errors=0.0,
                        skipped=0.0,
                        position=current_word - 1,
                        location=current_location,
                        mode=session.get("mode", "surah"),
                        page_number=session.get("page_number"),
                        juz_number=session.get("juz_number"),
                        user_uuid=session.get("user_uuid"),
                        word_status_map=wsm,  # NEW: From -r data
                        status="paused",
                        recite_time_seconds=recite_time_seconds,  # ⏱️ NEW: Tarteel-style time
                        time_stats=time_stats,  # ⏱️ NEW: Detailed time stats
                        start_page=start_page,  # 📄 FIX: Add page tracking
                        end_page=end_page,  # 📄 FIX: Add page tracking
                        pages_read=pages_read  # 📄 FIX: Add page tracking
                    )
                    print(f"💾 Session saved to Supabase on PAUSE: {current_location}, pages: {start_page}→{end_page} ({pages_read})")
                except Exception as e:
                    print(f"⚠️ Failed to save session on pause: {e}")
                
                await websocket.send_json({
                    "type": "paused",
                    "session_id": session.get("session_id"),  # FIX: Add session_id
                    "surah": session.get("surah", 1),  # FIX: Add missing surah field
                    "ayah": current_ayah,
                    "word": current_word,
                    "position": current_word - 1,  # FIX: Add position (0-indexed) for frontend
                    "location": current_location,
                    "expected_ayah": session.get("expected_ayah", 1),
                    "message": "Recitation paused"
                })

            elif mtype == "resume":
                # Resume recitation from paused state (same WebSocket session)
                session["status"] = "active"
                paused_duration = time.time() - session.get("paused_at", time.time())
                print(f"▶️ Session resumed after {paused_duration:.1f}s pause")
                
                # Get word colors from -r for frontend
                wsm = recitation_to_word_status_map(session["session_id"])
                
                await websocket.send_json({
                    "type": "resumed",
                    "session_id": session.get("session_id"),  # FIX: Add session_id
                    "surah": session.get("surah", 1),  # FIX: Add missing surah field
                    "ayah": session.get("current_ayah", 1),
                    "word": session.get("current_word", 1),
                    "position": session.get("current_word", 1) - 1,  # FIX: Add position (0-indexed)
                    "location": session.get("location", "1:1:1"),
                    "expected_ayah": session.get("expected_ayah", 1),
                    "word_status_map": wsm,  # NEW: From -r data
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
                
                # Parse location untuk restore position
                location = saved_data.get("location", f"{session['surah']}:1:1")
                session["location"] = location
                loc_parts = location.split(":")
                if len(loc_parts) >= 3:
                    session["current_ayah"] = int(loc_parts[1])
                    session["current_word"] = int(loc_parts[2])
                else:
                    session["current_ayah"] = 1
                    session["current_word"] = 1
                
                session["mode"] = saved_data.get("mode", "surah")
                session["user_uuid"] = saved_data.get("user_uuid")
                session["status"] = "active"
                
                # ✅ OPTIMIZED: Load verses from memory cache (pre-warmed on startup)
                session["verses"] = await text_aligner.get_surah_verses(session["surah"]) or []
                # Redis loading in background
                asyncio.create_task(load_quran_for_session(session["session_id"], session["surah"]))
                
                # Initialize word processor at correct position
                word_proc = WordProcessor(text_aligner)
                await word_proc.load_ayah_words(session["surah"], session["current_ayah"])
                word_processor_instances[session["session_id"]] = word_proc
                
                # Get stats from -r data
                wsm = recitation_to_word_status_map(continue_session_id)
                stats = calculate_stats_from_recitation(continue_session_id)
                
                print(f"[CONTINUE] Restored: location={session['location']}, words_read={stats['total']}, accuracy={stats['accuracy']:.1f}%")
                
                await websocket.send_json({
                    "type": "continued",
                    "session_id": continue_session_id,
                    "surah": session["surah"],
                    "ayah": session["current_ayah"],
                    "word": session["current_word"],
                    "location": session["location"],
                    "mode": session["mode"],
                    "page_number": session.get("page_number"),
                    "juz_number": session.get("juz_number"),
                    "word_status_map": wsm,  # NEW: From -r data
                    "stats": stats,  # NEW: From -r data
                    "message": f"Session continued from {session['location']}"
                })

            else:
                await websocket.send_json({"type": "error", "message": f"Unknown message type: {mtype}"})

    except WebSocketDisconnect:
        print("/ws/recite disconnected")
        
        # ✅ FIX BUG #1: Save session on disconnect (triggers will fire!)
        if session and session.get("session_id"):
            try:
                # Determine status: completed if read all ayahs, otherwise paused
                total_ayahs = len(session.get("verses", []))
                current_ayah = session.get("current_ayah", 1)
                current_word = session.get("current_word", 1)
                
                if total_ayahs > 0 and current_ayah >= total_ayahs:
                    final_status = "completed"
                else:
                    final_status = "paused"
                
                # Get page tracking stats
                start_page = None
                end_page = None
                pages_read = 0
                if session.get("page_tracker"):
                    pt = session["page_tracker"]
                    page_stats = pt.get_stats()
                    start_page = page_stats.get("start_page")
                    end_page = page_stats.get("end_page")
                    pages_read = page_stats.get("pages_read", 0)
                
                # Build location string
                final_location = f"{session.get('surah', 1)}:{current_ayah}:{current_word}"
                
                # Get word status map and stats from Redis
                wsm = recitation_to_word_status_map(session["session_id"])
                stats = calculate_stats_from_recitation(session["session_id"])
                
                # Get recite time from tracker
                recite_time_seconds = 0
                time_stats = {}
                if session["session_id"] in tarteel_time_trackers:
                    tracker = tarteel_time_trackers[session["session_id"]]
                    recite_time_seconds = int(tracker.get_recite_time())
                    time_stats = tracker.get_stats()
                
                print(f"💾 Saving session on disconnect:")
                print(f"   Session ID: {session['session_id']}")
                print(f"   Status: {final_status}")
                print(f"   Location: {final_location}")
                print(f"   Ayah: {current_ayah}/{total_ayahs}")
                print(f"   Pages: {start_page}→{end_page} ({pages_read} pages)")
                
                # Save to Supabase (matching PAUSE handler signature)
                await supabase_client.save_session(
                    session_id=session["session_id"],
                    user_name=session.get("user_name", "anonymous"),
                    surah_id=session.get("surah", 1),
                    ayah=current_ayah,
                    matched=stats.get("accuracy", 0.0),
                    errors=0.0,
                    skipped=0.0,
                    position=current_word - 1,
                    location=final_location,
                    mode=session.get("mode", "surah"),
                    page_number=session.get("page_number"),
                    juz_number=session.get("juz_number"),
                    user_uuid=session.get("user_uuid"),
                    word_status_map=wsm,
                    status=final_status,
                    recite_time_seconds=recite_time_seconds,
                    time_stats=time_stats,
                    start_page=start_page,
                    end_page=end_page,
                    pages_read=pages_read
                )
                
                print(f"✅ Session saved on disconnect: {final_status}")
                
                # Cleanup Redis keys
                if redis_client.is_available():
                    redis_client.client.delete(f"{session['session_id']}-q")
                    redis_client.client.delete(f"{session['session_id']}-r")
                
                # Cleanup trackers
                if session["session_id"] in tarteel_time_trackers:
                    del tarteel_time_trackers[session["session_id"]]
                if session["session_id"] in word_processor_instances:
                    del word_processor_instances[session["session_id"]]
                    
            except Exception as save_error:
                print(f"⚠️ Failed to save session on disconnect: {save_error}")
                import traceback
                print(f"   Traceback: {traceback.format_exc()}")
                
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
