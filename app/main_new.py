# app/main_new.py
"""
Qurani Recitation API - NEW MODULAR VERSION
Replaces the original monolithic main.py (2261 lines) with clean modular structure
"""

import os
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import routers
from .routers import health_router, session_router, websocket_router
from .routers.recite_router import ReciteWebSocketHandler

# Import services
from .services.time_tracker import tarteel_time_trackers
from .services.recitation_service import recitation_to_word_status_map, calculate_stats_from_recitation
from .services.session_service import get_session_metadata

# Import core services
from .whisper_service import WhisperService
from .text_alignment import TextAligner
from .vad_service import VADService
from .supabase_client import SupabaseClient
from .word_processor import WordProcessor
from .redis_client import redis_client
from .page_tracker import page_tracker
from .duration_tracker import get_or_create_tracker, remove_tracker

# Audio Quality & Tajweed Modules
AUDIO_QUALITY_AVAILABLE = False
audio_quality_analyzer = None
audio_enhancer = None
noise_classifier = None

try:
    from .audio.quality_analyzer import AudioQualityAnalyzer
    from .audio.enhancer import AudioEnhancer
    from .audio.noise_classifier import NoiseClassifier
    AUDIO_QUALITY_AVAILABLE = True
except ImportError as e:
    print(f"[WARN] Audio quality modules not available: {e}")

TAJWEED_AVAILABLE = False
tajweed_analyzer = None
makharij_analyzer = None

try:
    from .tajweed.analyzer import TajweedAnalyzer
    from .tajweed.makharij_analyzer import MakhrijAnalyzer
    TAJWEED_AVAILABLE = True
except ImportError as e:
    print(f"[WARN] Tajweed analysis modules not available: {e}")


# ============================================================================
# FASTAPI APP INITIALIZATION
# ============================================================================

app = FastAPI(
    title="Qurani Recitation API",
    description="GPU Accelerated Quran Recitation API with Audio Quality & Tajweed Analysis",
    version="2.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health_router)
app.include_router(session_router)
app.include_router(websocket_router)


# ============================================================================
# CORE SERVICE INSTANCES
# ============================================================================

model_path = os.getenv(
    "MODEL_PATH", 
    r"D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani\app\whisper-large-v3-turbo-ar-quran" 
)
whisper_service = WhisperService(model_path=model_path)
text_aligner = TextAligner()
vad_service = VADService()
supabase_client = SupabaseClient()

# Word processor instances per session
word_processor_instances = {}

# Initialize audio quality services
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
        enable_voice_enhancement=False
    )
    noise_classifier = NoiseClassifier()
    print("[OK] Audio Quality & Enhancement modules loaded")

# Initialize Tajweed services
if TAJWEED_AVAILABLE:
    tajweed_analyzer = TajweedAnalyzer()
    makharij_analyzer = MakhrijAnalyzer()
    print("[OK] Tajweed Analysis modules loaded")


# ============================================================================
# STARTUP EVENT
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    
    print("=" * 60)
    print("STARTUP: Initializing Services (MODULAR v2.0)")
    print("=" * 60)
    
    if redis_client.is_available():
        print("[OK] Redis connected")
    else:
        print("[WARN] Redis not available")
    
    await page_tracker.load_cache()
    print("[OK] PageTracker cache loaded")
    
    print("[OK] Ready to receive requests")
    print("=" * 60)


# ============================================================================
# MAIN RECITATION WEBSOCKET - /ws/recite
# ============================================================================

@app.websocket("/ws/recite")
async def websocket_recite(websocket: WebSocket):
    """
    Main recitation WebSocket endpoint
    Uses modular ReciteWebSocketHandler
    """
    try:
        handler = ReciteWebSocketHandler(
            websocket=websocket,
            whisper_service=whisper_service,
            text_aligner=text_aligner,
            vad_service=vad_service,
            supabase_client=supabase_client,
            word_processor_class=WordProcessor,
            page_tracker=page_tracker,
            redis_client=redis_client,
            audio_quality_analyzer=audio_quality_analyzer,
            audio_enhancer=audio_enhancer,
            tajweed_analyzer=tajweed_analyzer,
            duration_tracker_factory=get_or_create_tracker,
        )
        
        await handler.handle()
    except Exception as e:
        # Catch any unhandled exception to prevent server crash
        import traceback
        print(f"[ERROR] /ws/recite unhandled exception: {e}")
        print(f"[ERROR] Traceback: {traceback.format_exc()}")
        # Don't re-raise - just log and let the connection close gracefully


# ============================================================================
# MUSHAF PAGES API
# ============================================================================

@app.get("/api/mushaf/page/{page_number}")
async def get_mushaf_page_api(page_number: int):
    """HTTP API endpoint for Mushaf page data"""
    if page_number < 1 or page_number > 604:
        return {"error": "Page number must be between 1 and 604"}
    
    page_data = await text_aligner.get_mushaf_page(page_number)
    return page_data


@app.websocket("/ws/mushaf")
async def websocket_mushaf(websocket: WebSocket):
    """WebSocket endpoint for Mushaf sliding pages"""
    from .websocket_mushaf import MushafWebSocketHandler
    
    handler = MushafWebSocketHandler(
        websocket=websocket,
        whisper_service=whisper_service,
        text_aligner=text_aligner
    )
    
    await handler.handle()


# ============================================================================
# RUN WITH UVICORN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
