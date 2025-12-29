# # app/main_modular.py
# """
# Qurani Recitation API - Modular Entry Point
# This is the new modular version of main.py
# """

# import os
# from fastapi import FastAPI, WebSocket
# from fastapi.middleware.cors import CORSMiddleware
# from dotenv import load_dotenv

# # Load environment variables
# load_dotenv()

# # Import routers
# from .routers import health_router, session_router, websocket_router

# # Import services (for initialization)
# from .services.time_tracker import tarteel_time_trackers

# # Import core services
# from .whisper_service import WhisperService
# from .text_alignment import TextAligner
# from .vad_service import VADService
# from .supabase_client import SupabaseClient
# from .word_processor import WordProcessor
# from .redis_client import redis_client
# from .page_tracker import page_tracker

# # Audio Quality & Tajweed Modules
# try:
#     from .audio.quality_analyzer import AudioQualityAnalyzer
#     from .audio.enhancer import AudioEnhancer
#     from .audio.noise_classifier import NoiseClassifier
#     from .audio.stream_monitor import AudioStreamMonitor
#     AUDIO_QUALITY_AVAILABLE = True
# except ImportError as e:
#     print(f"[WARN] Audio quality modules not available: {e}")
#     AUDIO_QUALITY_AVAILABLE = False

# try:
#     from .tajweed.analyzer import TajweedAnalyzer
#     from .tajweed.makharij_analyzer import MakhrijAnalyzer
#     TAJWEED_AVAILABLE = True
# except ImportError as e:
#     print(f"[WARN] Tajweed analysis modules not available: {e}")
#     TAJWEED_AVAILABLE = False


# # ============================================================================
# # FASTAPI APP INITIALIZATION
# # ============================================================================

# app = FastAPI(
#     title="Qurani Recitation API",
#     description="GPU Accelerated Quran Recitation API with Audio Quality & Tajweed Analysis",
#     version="2.0.0"
# )

# # CORS middleware
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # Include routers
# app.include_router(health_router)
# app.include_router(session_router)
# app.include_router(websocket_router)


# # ============================================================================
# # WEBSOCKET HANDLERS (Manual Wiring)
# # ============================================================================

# from .routers.recite_router import ReciteWebSocketHandler
# # Mushaf handler import - handled inside function or lazy import if needed
# # from .websocket_mushaf import MushafWebSocketHandler 


# # ============================================================================
# # CORE SERVICE INSTANCES
# # ============================================================================

# model_path = os.getenv(
#     "MODEL_PATH", 
#     r"D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani\app\whisper-large-v3-turbo-ar-quran"
# )
# whisper_service = WhisperService(model_path=model_path)
# text_aligner = TextAligner()
# vad_service = VADService()
# supabase_client = SupabaseClient()

# # Word processor instances per session
# word_processor_instances = {}

# # Audio quality services
# audio_quality_analyzer = None
# audio_enhancer = None
# noise_classifier = None

# if AUDIO_QUALITY_AVAILABLE:
#     audio_quality_analyzer = AudioQualityAnalyzer(
#         min_snr_db=10.0,
#         min_volume_db=-30.0,
#         max_volume_db=-3.0,
#         min_clarity_score=60.0
#     )
#     audio_enhancer = AudioEnhancer(
#         enable_noise_reduction=True,
#         enable_normalization=True,
#         enable_highpass=True,
#         enable_voice_enhancement=False
#     )
#     noise_classifier = NoiseClassifier()
#     print("[OK] Audio Quality & Enhancement modules loaded")

# # Tajweed services
# tajweed_analyzer = None
# makharij_analyzer = None

# if TAJWEED_AVAILABLE:
#     tajweed_analyzer = TajweedAnalyzer()
#     makharij_analyzer = MakhrijAnalyzer()
#     print("[OK] Tajweed Analysis modules loaded")


# # ============================================================================
# # STARTUP EVENT
# # ============================================================================

# @app.on_event("startup")
# async def startup_event():
#     """Initialize services on startup - LIGHTWEIGHT"""
    
#     print("=" * 60)
#     print("STARTUP: Initializing Services (MODULAR)")
#     print("=" * 60)
    
#     if redis_client.is_available():
#         print("[OK] Redis connected - for session state only")
#         print("     Key format: {session_id}-r (recitation status)")
#         print("     Key format: {session_id}-s (session metadata)")
#     else:
#         print("[WARN] Redis not available")
    
#     # Load page tracker cache
#     await page_tracker.load_cache()
#     print("[OK] PageTracker cache loaded")
    
#     print("[OK] Ready to receive expected_words from Flutter")
#     print("[OK] No Quran cache needed - data comes from Flutter SQLite")
    
#     print("=" * 60)



# # ============================================================================
# # MAIN RECITATION WEBSOCKET - /ws/recite
# # ============================================================================

# @app.websocket("/ws/recite")
# async def websocket_recite(websocket: WebSocket):
#     """
#     Main recitation WebSocket endpoint
#     Uses modular ReciteWebSocketHandler
#     """
#     try:
#         from .duration_tracker import get_or_create_tracker
        
#         handler = ReciteWebSocketHandler(
#             websocket=websocket,
#             whisper_service=whisper_service,
#             text_aligner=text_aligner,
#             vad_service=vad_service,
#             supabase_client=supabase_client,
#             word_processor_class=WordProcessor,
#             page_tracker=page_tracker,
#             redis_client=redis_client,
#             audio_quality_analyzer=audio_quality_analyzer,
#             audio_enhancer=audio_enhancer,
#             tajweed_analyzer=tajweed_analyzer,
#             duration_tracker_factory=get_or_create_tracker,
#         )
        
#         await handler.handle()
#     except Exception as e:
#         # Catch any unhandled exception to prevent server crash
#         import traceback
#         print(f"[ERROR] /ws/recite unhandled exception: {e}")
#         print(f"[ERROR] Traceback: {traceback.format_exc()}")


# # ============================================================================
# # MUSHAF PAGES API
# # ============================================================================

# @app.get("/api/mushaf/page/{page_number}")
# async def get_mushaf_page_api(page_number: int):
#     """HTTP API endpoint for Mushaf page data"""
#     if page_number < 1 or page_number > 604:
#         return {"error": "Page number must be between 1 and 604"}
    
#     page_data = await text_aligner.get_mushaf_page(page_number)
#     return page_data


# @app.websocket("/ws/mushaf")
# async def websocket_mushaf(websocket: WebSocket):
#     """WebSocket endpoint for Mushaf sliding pages"""
#     from .websocket_mushaf import MushafWebSocketHandler
    
#     handler = MushafWebSocketHandler(
#         websocket=websocket,
#         whisper_service=whisper_service,
#         text_aligner=text_aligner
#     )
    
#     await handler.handle()


# # ============================================================================
# # EXPORT FOR USE IN WEBSOCKET HANDLERS
# # ============================================================================

# def get_whisper_service():
#     return whisper_service

# def get_text_aligner():
#     return text_aligner

# def get_vad_service():
#     return vad_service

# def get_supabase_client():
#     return supabase_client


# # ============================================================================
# # RUN WITH UVICORN
# # ============================================================================

# if __name__ == "__main__":
#     import uvicorn
#     uvicorn.run(app, host="0.0.0.0", port=8000)
