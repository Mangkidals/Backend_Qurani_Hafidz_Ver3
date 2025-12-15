# app/routers/health_router.py
"""
Health Check and Root Endpoint Router
"""

import torch
from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/")
async def root():
    """Root endpoint with system information"""
    from ..whisper_service import WhisperService
    import os
    
    # Check for audio quality modules
    try:
        from ..audio.quality_analyzer import AudioQualityAnalyzer
        AUDIO_QUALITY_AVAILABLE = True
    except ImportError:
        AUDIO_QUALITY_AVAILABLE = False
    
    # Check for Tajweed modules
    try:
        from ..tajweed.analyzer import TajweedAnalyzer
        TAJWEED_AVAILABLE = True
    except ImportError:
        TAJWEED_AVAILABLE = False
    
    gpu_info = {}
    if torch.cuda.is_available():
        gpu_info = {
            "gpu_name": torch.cuda.get_device_name(),
            "gpu_memory_gb": round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1),
            "cuda_version": torch.version.cuda
        }
    
    return {
        "message": "Qurani Recitation API - GPU Accelerated with Audio Quality & Tajweed Analysis",
        "status": "running",
        "gpu_required": True,
        "gpu_available": torch.cuda.is_available(),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "gpu_info": gpu_info,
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


@router.get("/health")
async def health_check():
    """Simple health check endpoint"""
    return {"status": "healthy", "gpu_available": torch.cuda.is_available()}
