from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


GPU_INFO_EXAMPLE = {
    "gpu_name": "NVIDIA RTX 4090",
    "gpu_memory_gb": 24.0,
    "cuda_version": "12.4",
}

MODEL_INFO_EXAMPLE = {
    "model_type": "HuggingFace Transformers Whisper",
    "model_id": "tarteel-ai/whisper-base-ar-quran",
    "device": "cuda:0",
    "torch_dtype": "torch.float16",
    "cuda_available": True,
    "gpu_name": "NVIDIA RTX 4090",
    "memory_allocated_mb": "512.0",
    "memory_reserved_mb": "1024.0",
}

ROOT_FEATURES_EXAMPLE = {
    "audio_quality_analysis": True,
    "audio_enhancement": True,
    "tajweed_detection": True,
    "makharij_analysis": False,
    "real_time_quality_alerts": True,
    "tartib_sequence_tracking": True,
}

SESSION_SNAPSHOT_EXAMPLE = {
    "session_id": "session_1700000000",
    "surah_id": 36,
    "ayah": 5,
    "position": 42,
    "verse_status": {"5": "matched"},
    "tartib_status": {"1": "correct", "2": "correct", "3": "skipped"},
    "updated_at": "2025-11-19T08:15:30Z",
}

MUSHAF_PAGE_EXAMPLE = {
    "page": 12,
    "total_lines": 15,
    "lines": [
        {
            "line_number": 1,
            "is_centered": False,
            "line_type": "normal",
            "surah_number": 2,
            "words": [
                {"id": 1001, "text": "الٓمٓ", "surah": 2, "ayah": 1, "word": 1, "location": 1001}
            ],
        }
    ],
    "error": None,
}

WEBSOCKET_EXAMPLE = {
    "catalog": [
        {
            "path": "/ws/recite",
            "summary": "Production recitation channel",
            "description": "Streams audio chunks to Whisper and emits feedback.",
            "usage": "1) POST /live/start to get sessionId 2) Connect to ws://.../ws/recite?token=... 3) Send start + audio messages",
            "messages": {
                "ingress": [
                    {"type": "start", "payload": {"surah": 1, "ayah": 1}},
                    {"type": "audio", "payload": {"chunk": "<base64>", "sequence": 1}},
                ],
                "egress": [
                    {"type": "word_feedback", "payload": {"ayah": 1, "word_index": 0, "status": "matched"}},
                ],
            },
            "examples": {
                "start": {"type": "start", "payload": {"surah": 1, "ayah": 1}},
                "word_feedback": {
                    "type": "word_feedback",
                    "payload": {
                        "ayah": 1,
                        "word_index": 0,
                        "expected_word": "الحمد",
                        "transcribed_word": "الحمد",
                        "status": "matched",
                        "similarity": 0.93,
                    },
                },
            },
        }
    ]
}

LAST_SESSION_RESPONSE_EXAMPLE = {
    "success": True,
    "session": SESSION_SNAPSHOT_EXAMPLE,
    "message": None,
    "error": None,
}

START_SESSION_RESPONSE_EXAMPLE = {
    "sessionId": "session_1700001000",
    "surah_id": 36,
    "ayah": 1,
    "message": "Session started for Surah 36, Ayah 1",
}


class APISchema(BaseModel):
    """Shared base model that disables protected namespace checks for model_* fields."""

    model_config = ConfigDict(protected_namespaces=())


class GPUInfo(APISchema):
    """Metadata about the GPU on which Whisper is running."""

    model_config = ConfigDict(
        protected_namespaces=(),
        json_schema_extra={"example": GPU_INFO_EXAMPLE},
    )
    gpu_memory_gb: Optional[float] = Field(
        None,
        description="Total GPU memory expressed in gigabytes",
        examples=[24.0],
    )
    cuda_version: Optional[str] = Field(
        None,
        description="Detected CUDA runtime version",
        examples=["12.4"],
    )


class ModelInfo(APISchema):
    """Runtime data exposed by WhisperService.get_model_info."""

    model_config = ConfigDict(
        protected_namespaces=(),
        json_schema_extra={"example": MODEL_INFO_EXAMPLE},
    )

    model_type: str = Field(
        ..., description="Implementation used for ASR", examples=["HuggingFace Transformers Whisper"]
    )
    model_id: Optional[str] = Field(
        None,
        description="Resolved model identifier or path",
        examples=["tarteel-ai/whisper-base-ar-quran"],
    )
    device: str = Field(..., description="Torch device in use", examples=["cuda:0", "cpu"])
    torch_dtype: str = Field(
        ..., description="Precision used during inference", examples=["torch.float16"]
    )
    cuda_available: bool = Field(..., description="Whether torch detects CUDA support")
    gpu_name: Optional[str] = Field(None, description="Readable GPU name if present")
    memory_allocated_mb: Optional[str] = Field(
        None, description="Current VRAM allocation", examples=["512.0"]
    )
    memory_reserved_mb: Optional[str] = Field(
        None, description="Current VRAM reservation", examples=["1024.0"]
    )


class RootFeatures(APISchema):
    model_config = ConfigDict(
        protected_namespaces=(),
        json_schema_extra={"example": ROOT_FEATURES_EXAMPLE},
    )

    audio_quality_analysis: bool = Field(
        ..., description="Calculate SNR/volume/clarity metrics on incoming chunks"
    )
    audio_enhancement: bool = Field(
        ..., description="Apply optional noise reduction + normalization before ASR"
    )
    tajweed_detection: bool = Field(
        ..., description="Run Ghunnah/Qalqalah/Madd detectors on aligned text"
    )
    makharij_analysis: bool = Field(
        ..., description="Flag pronunciation point deviations where supported"
    )
    real_time_quality_alerts: bool = Field(
        ..., description="Send warnings to clients when quality thresholds fail"
    )
    tartib_sequence_tracking: bool = Field(
        ..., description="Track whether ayat are read in the correct order"
    )


class RootResponse(APISchema):
    """Response schema for GET /."""

    model_config = ConfigDict(
        protected_namespaces=(),
        json_schema_extra={
            "example": {
                "message": "Qurani Recitation API - GPU Accelerated with Audio Quality & Tajweed Analysis",
                "status": "running",
                "gpu_required": True,
                "gpu_available": True,
                "device": "cuda:0",
                "gpu_info": GPU_INFO_EXAMPLE,
                "model_info": MODEL_INFO_EXAMPLE,
                "target_latency": "< 1.5 seconds",
                "precision": "float16 (mixed precision)",
                "features": ROOT_FEATURES_EXAMPLE,
                "new_features": [
                    "✨ Audio Quality Analysis (SNR, Volume, Clarity)",
                    "🔊 Noise Reduction & Enhancement",
                ],
            }
        },
    )

    message: str = Field(
        ..., description="Friendly banner explaining what the service delivers"
    )
    status: str = Field(..., description="One-word health state (e.g. running)")
    gpu_required: bool = Field(..., description="Whether GPUs are expected for best quality")
    gpu_available: bool = Field(..., description="Current machine CUDA availability")
    device: str = Field(..., description="Torch device string used by Whisper")
    gpu_info: GPUInfo = Field(..., description="Hardware snapshot for clients")
    model_info: ModelInfo = Field(..., description="Deque of loaded Whisper metadata")
    target_latency: str = Field(
        ..., description="Human-readable target round-trip latency"
    )
    precision: str = Field(..., description="Computation precision applied by the model")
    features: RootFeatures = Field(
        ..., description="Flags toggling optional server-side analyses"
    )
    new_features: List[str] = Field(
        default_factory=list,
        description="Short marketing-style bullets to highlight recently added functionality",
    )


class SessionSnapshot(APISchema):
    model_config = ConfigDict(
        protected_namespaces=(), json_schema_extra={"example": SESSION_SNAPSHOT_EXAMPLE}
    )

    session_id: str = Field(..., description="Identifier returned by /live/start")
    surah_id: int = Field(..., description="Current surah number")
    ayah: int = Field(..., description="Current ayah number within the surah")
    position: int = Field(
        0,
        description="Caller-defined cursor (e.g. milliseconds into the ayah)",
    )
    verse_status: Dict[str, Any] = Field(
        default_factory=dict, description="Per-ayah evaluation map"
    )
    tartib_status: Dict[str, Any] = Field(
        default_factory=dict, description="Sequence compliance map"
    )
    updated_at: Optional[str] = Field(
        None, description="ISO timestamp from Supabase"
    )


class LastSessionResponse(APISchema):
    """Response schema for the resume-session lookup endpoint."""

    model_config = ConfigDict(
        protected_namespaces=(), json_schema_extra={"example": LAST_SESSION_RESPONSE_EXAMPLE}
    )

    success: bool = Field(..., description="True when a paused session was found")
    session: Optional[SessionSnapshot] = Field(
        None, description="Snapshot data when success=True"
    )
    message: Optional[str] = Field(
        None, description="Friendly explanation when no session is found"
    )
    error: Optional[str] = Field(None, description="Error description on failure")


class StartSessionResponse(APISchema):
    """Response schema for POST /live/start/{surah_id}/{ayah}."""

    model_config = ConfigDict(
        protected_namespaces=(), json_schema_extra={"example": START_SESSION_RESPONSE_EXAMPLE}
    )

    sessionId: str = Field(..., description="Server-issued session identifier")
    surah_id: int = Field(..., description="Surah that will be recited")
    ayah: int = Field(..., description="Ayah index that the client requested")
    message: str = Field(..., description="Confirmation text for UI display")


class MushafWord(APISchema):
    id: int = Field(..., description="Primary key from the words table", examples=[1001])
    text: str = Field(..., description="Rendered Arabic text", examples=["الٓمٓ"])
    surah: Optional[int] = Field(None, description="Surah this word belongs to")
    ayah: Optional[int] = Field(None, description="Ayah number within the surah")
    word: Optional[int] = Field(None, description="Word index within ayah")
    location: Optional[int] = Field(
        None, description="Absolute Mushaf word location"
    )


class MushafLine(APISchema):
    line_number: int = Field(..., description="One-based index within the page")
    is_centered: bool = Field(..., description="Whether the line is visually centered")
    line_type: Optional[str] = Field(
        None, description="Visual layout classification for the line"
    )
    surah_number: Optional[int] = None
    words: List[MushafWord] = Field(default_factory=list)


class MushafPageResponse(APISchema):
    """Response schema for GET /api/mushaf/page/{page_number}."""

    model_config = ConfigDict(
        protected_namespaces=(), json_schema_extra={"example": MUSHAF_PAGE_EXAMPLE}
    )

    page: int = Field(..., description="Requested Mushaf page number")
    total_lines: int = Field(..., description="How many lines the page contains")
    lines: List[MushafLine] = Field(default_factory=list, description="Line content")
    error: Optional[str] = Field(None, description="Set when Supabase returns an error")


class WebsocketMessage(APISchema):
    type: str = Field(..., description="Message type string sent over the socket")
    payload: Dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary JSON payload for that message"
    )


class WebsocketChannel(APISchema):
    path: str = Field(..., description="WebSocket route path")
    summary: str = Field(..., description="One-line identifier for the channel")
    description: str = Field(..., description="Detailed explanation of the workflow")
    usage: str = Field(..., description="Step-by-step instructions for connecting and streaming")
    messages: Dict[str, List[WebsocketMessage]] = Field(
        ..., description="Ingress/Egress message catalogs"
    )
    examples: Dict[str, Any] = Field(
        default_factory=dict,
        description="Concrete JSON snippets (connect, audio chunk, feedback, etc.)",
    )


class WebsocketCatalogResponse(APISchema):
    model_config = ConfigDict(
        protected_namespaces=(), json_schema_extra={"example": WEBSOCKET_EXAMPLE}
    )

    catalog: List[WebsocketChannel] = Field(
        ..., description="Documented WebSocket channels"
    )
