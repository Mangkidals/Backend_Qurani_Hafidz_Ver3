# 🚀 Qurani Hafidz Backend - FastAPI + Whisper AI

Real-time Quran recitation backend with GPU-accelerated speech recognition.

## 📋 Features

- ✅ **WebSocket Server** for real-time audio streaming
- ✅ **Whisper AI** with CUDA GPU acceleration
- ✅ **Voice Activity Detection** (VAD)
- ✅ **Arabic Text Alignment** for word-level feedback
- ✅ **Supabase Integration** via REST API

## 🛠️ Prerequisites

- Python 3.12+
- NVIDIA GPU with CUDA support (recommended)
- CUDA Toolkit 12.7
- 8GB+ RAM

## 🚀 Quick Setup

### Option 1: Automated Setup (Recommended)

```powershell
# Run the setup script
.\setup.ps1
```

### Option 2: Manual Setup

#### 1. Create Virtual Environment

```powershell
py -3.12 -m venv venv
venv\Scripts\activate
```

#### 2. Install PyTorch with CUDA

```powershell
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu127
```

#### 3. Install Dependencies

```powershell
pip install -r requirements.txt
```

#### 4. Configure Environment

```powershell
cp .env.example .env
```

Edit `.env` with your Supabase credentials (optional).

## ▶️ Running the Server

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Or for production:

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

## 🧪 Testing

Visit http://localhost:8000 to see:

```json
{
  "message": "Qurani Recitation API",
  "status": "running",
  "gpu_available": true,
  "device": "cuda"
}
```

## 📁 Project Structure

```
backend_cuda_qurani/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app + WebSocket
│   ├── whisper_service.py   # Whisper AI transcription
│   ├── text_alignment.py    # Arabic text comparison
│   ├── vad_service.py       # Voice Activity Detection
│   └── supabase_client.py   # Database client
├── requirements.txt          # Python dependencies
├── .env.example             # Environment template
├── setup.ps1                # Automated setup script
└── README.md                # This file
```

## 🔧 Configuration

### Environment Variables

Create a `.env` file:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your_service_role_key_here
MODEL_NAME=base
HOST=0.0.0.0
PORT=8000
```

### Whisper Model

The default model is `base`. For better accuracy, use:

```python
# In whisper_service.py
self.model = whisper.load_model("medium")  # or "large"
```

For Quran-specific model (recommended):
1. Download from: https://huggingface.co/tarteel-ai/whisper-base-ar-quran
2. Update model path in `whisper_service.py`

## 🎯 API Endpoints

### GET `/`
Health check endpoint

**Response:**
```json
{
  "message": "Qurani Recitation API",
  "status": "running",
  "gpu_available": true,
  "device": "cuda"
}
```

### WebSocket `/ws/recite`
Real-time recitation endpoint

**Client Messages:**

1. Start Recording:
```json
{
  "type": "start",
  "surah": 36
}
```

2. Send Audio:
```json
{
  "type": "audio",
  "data": "base64_encoded_pcm_audio"
}
```

3. Stop Recording:
```json
{
  "type": "stop"
}
```

**Server Messages:**

1. Progress Feedback:
```json
{
  "type": "progress",
  "ayah": 1,
  "words": [
    {"text": "يس", "status": "matched"},
    {"text": "والقرآن", "status": "mismatched"}
  ]
}
```

2. Final Summary:
```json
{
  "type": "summary",
  "matched": 85.5,
  "errors": 10.2,
  "skipped": 4.3
}
```

## 🔥 Performance Optimization

### GPU Memory

Reduce memory usage for low-end GPUs:

```python
# In whisper_service.py
self.model = whisper.load_model("tiny")  # or "base"
```

### Chunk Duration

Adjust for faster feedback:

```python
# In main.py
chunk_duration = 2.0  # Reduce from 3.0
```

### Batch Processing

For multiple simultaneous users:

```python
# In main.py
uvicorn app.main:app --workers 4
```

## 🐛 Troubleshooting

### GPU Not Detected

```powershell
python -c "import torch; print(torch.cuda.is_available())"
```

If False:
- Check CUDA installation
- Reinstall PyTorch with correct CUDA version
- Verify GPU drivers

### WebSocket Connection Issues

- Check firewall settings
- Ensure port 8000 is open
- Update CORS settings in `main.py`

### Memory Errors

- Use smaller Whisper model (`tiny` or `base`)
- Reduce chunk duration
- Close other GPU applications

## 📊 Performance Metrics

| GPU | Model | Latency | Memory |
|-----|-------|---------|--------|
| RTX 3050 | tiny | ~0.5s | 1GB |
| RTX 3050 | base | ~1.0s | 2GB |
| RTX 3060 | medium | ~1.5s | 4GB |
| RTX 4090 | large | ~2.0s | 8GB |

## 🚢 Deployment

### Local Server

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Cloud Deployment

**RunPod:**
- GPU: RTX 3090 or A5000
- Cost: ~$0.20/hour
- Setup: Upload code, run setup.ps1, start server

**AWS EC2:**
- Instance: g4dn.xlarge
- GPU: T4
- Setup: Install CUDA, Python, dependencies

**Google Cloud:**
- Instance: n1-standard-4 + T4 GPU
- Setup: Similar to AWS

## 📄 License

Educational purposes only.

## 🙏 Credits

- OpenAI Whisper
- Tarteel.ai
- FastAPI
- PyTorch

---

**Built with ❤️ for the Muslim community**
