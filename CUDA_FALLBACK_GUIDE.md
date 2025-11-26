# 🔄 CUDA Fallback to CPU Guide

## Overview

Backend sekarang **otomatis fallback ke CPU** jika CUDA tidak available atau error. Ini memastikan aplikasi tetap jalan meskipun tidak ada GPU.

## Priority Order

```
1️⃣ CUDA GPU (float16) → Fastest, recommended
   ↓ (if failed)
2️⃣ CPU (float32) → Slower, but functional (last resort)
```

---

## Fallback Scenarios

### Scenario 1: CUDA Not Detected
```bash
# Log output:
🔍 Loading HuggingFace Whisper model...
============================================================
🖥️  CUDA Available: False
⚠️  CUDA not available or failed
🔄 Falling back to CPU (slower, but functional)
✅ Using CPU: cpu (float32)
⏱️  Note: CPU inference will be significantly slower than GPU
============================================================
```

**Trigger:** No CUDA installation or GPU

---

### Scenario 2: CUDA Detected But Initialization Failed
```bash
# Log output:
🔍 Loading HuggingFace Whisper model...
============================================================
🖥️  CUDA Available: True
🔧 GPU Device: NVIDIA GeForce RTX 3060
💾 CUDA Memory: 12.0 GB
⚠️  CUDA detected but initialization failed: [error message]
⚠️  Falling back to CPU...
✅ Using CPU: cpu (float32)
⏱️  Note: CPU inference will be significantly slower than GPU
============================================================
```

**Trigger:** CUDA driver issue, incompatible version

---

### Scenario 3: Model Load Failed on GPU (Out of Memory)
```bash
# Log output:
============================================================
🖥️  CUDA Available: True
🔧 GPU Device: NVIDIA GeForce GTX 1050
💾 CUDA Memory: 4.0 GB
✅ Using CUDA GPU: cuda:0 (float16)
============================================================
📥 Loading model from: tarteel-ai/whisper-base-ar-quran
❌ CUDA error during model load: CUDA out of memory. Tried to allocate...
🔄 Attempting CPU fallback...
✅ Model successfully loaded on CPU (fallback)
```

**Trigger:** GPU memory insufficient for model

---

### Scenario 4: Pipeline Creation Failed
```bash
# Log output:
============================================================
✅ Model ready on cuda:0
🔧 Creating ASR pipeline on cuda:0...
❌ Pipeline creation error: [error message]
🔄 Retrying with CPU...
✅ Pipeline created on CPU (fallback)
============================================================
```

**Trigger:** Pipeline initialization issue

---

### Scenario 5: SUCCESS - GPU Working
```bash
# Log output:
🔍 Loading HuggingFace Whisper model...
============================================================
🖥️  CUDA Available: True
🔧 GPU Device: NVIDIA GeForce RTX 3060
💾 CUDA Memory: 12.0 GB
✅ Using CUDA GPU: cuda:0 (float16)
============================================================
📥 Loading model from: tarteel-ai/whisper-base-ar-quran
✅ Model loaded successfully
📤 Moving model to cuda:0...
✅ Model ready on cuda:0
🔧 Creating ASR pipeline on cuda:0...
✅ Pipeline created (batch_size=8)
============================================================
✅ Whisper model loaded successfully on GPU
💾 GPU Memory Allocated: 1234.5 MB
============================================================
```

**This is the ideal scenario!** 🎉

---

## Technical Details

### Device Settings

| Mode | Device | Device Index | torch_dtype | Batch Size |
|------|--------|-------------|-------------|-----------|
| **GPU (CUDA)** | `cuda:0` | `0` | `torch.float16` | `8` |
| **CPU (Fallback)** | `cpu` | `-1` | `torch.float32` | `1` |

### Performance Comparison

| Operation | GPU (CUDA) | CPU |
|-----------|-----------|-----|
| **Model Loading** | ~3-5 seconds | ~5-10 seconds |
| **Transcription (10s audio)** | ~0.5-1 second | ~5-10 seconds |
| **Memory Usage** | ~1-2 GB VRAM | ~2-4 GB RAM |

**CPU is ~10x slower than GPU!** ⚠️

---

## Testing Fallback

### Test 1: Force CPU Mode
```bash
# Set environment variable before running
export CUDA_VISIBLE_DEVICES=""
python -m app.main

# Expected: Should fallback to CPU
```

### Test 2: Check Current Device
```python
# In Python/Backend
from app.whisper_service import WhisperService

service = WhisperService()
info = service.get_model_info()
print(info)

# Output:
# {
#   "model_type": "HuggingFace Transformers Whisper",
#   "device": "cuda:0" or "cpu",
#   "torch_dtype": "torch.float16" or "torch.float32",
#   "cuda_available": True or False,
#   "gpu_name": "NVIDIA XXX" or "N/A (using CPU)"
# }
```

### Test 3: Transcription Test
```python
import numpy as np
from app.whisper_service import WhisperService

# Initialize (will auto-detect and fallback if needed)
service = WhisperService()

# Test audio (1 second of silence at 16kHz)
test_audio = np.zeros(16000, dtype=np.float32)

# Transcribe
result = service.transcribe(test_audio)
print(f"Device used: {service.device}")
print(f"Transcription: {result}")
```

---

## Environment Requirements

### For GPU (Recommended)
```
✅ CUDA 11.8 or 12.x
✅ NVIDIA GPU with 4GB+ VRAM
✅ PyTorch with CUDA support
✅ NVIDIA drivers installed
```

### For CPU (Fallback)
```
✅ Just PyTorch (CPU version)
✅ No CUDA required
✅ No GPU required
⚠️  But slower performance!
```

---

## Installation Commands

### GPU Mode (Recommended)
```bash
# Install PyTorch with CUDA 11.8
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# OR for CUDA 12.1
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
```

### CPU Mode (Fallback)
```bash
# Install PyTorch CPU-only
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
```

---

## Troubleshooting

### Problem: Always Falls Back to CPU
**Symptom:** Log shows "CUDA Available: False"

**Solutions:**
1. Check CUDA installation:
   ```bash
   nvidia-smi
   nvcc --version
   ```

2. Check PyTorch CUDA support:
   ```python
   import torch
   print(torch.cuda.is_available())  # Should be True
   print(torch.version.cuda)  # Should show CUDA version
   ```

3. Reinstall PyTorch with CUDA:
   ```bash
   pip uninstall torch torchvision torchaudio
   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
   ```

---

### Problem: CUDA Out of Memory
**Symptom:** "CUDA out of memory" error, then fallback to CPU

**Solutions:**
1. Close other applications using GPU
2. Use smaller batch size (already auto-adjusted)
3. Use CPU mode intentionally:
   ```bash
   export CUDA_VISIBLE_DEVICES=""
   ```

---

### Problem: Very Slow Transcription
**Symptom:** Transcription takes 5-10 seconds per utterance

**Check:**
```python
from app.whisper_service import WhisperService
service = WhisperService()
print(f"Device: {service.device}")  # Should be "cuda:0" for fast
```

**If shows "cpu":** GPU not being used, check CUDA installation

---

## Model Info API

Backend exposes model info via WebSocket or HTTP:

```python
GET /model_info

Response:
{
  "model_type": "HuggingFace Transformers Whisper",
  "model_id": "tarteel-ai/whisper-base-ar-quran",
  "device": "cuda:0",  # or "cpu"
  "torch_dtype": "torch.float16",  # or "torch.float32"
  "cuda_available": true,
  "gpu_name": "NVIDIA GeForce RTX 3060",
  "memory_allocated_mb": "1234.5",
  "memory_reserved_mb": "1500.0"
}
```

---

## Benefits of Fallback System

✅ **Reliability:** App works even without GPU
✅ **Development:** Can develop on CPU-only machines
✅ **Testing:** Easy to test both modes
✅ **User-Friendly:** No complex setup for basic users
✅ **Production:** Graceful degradation

⚠️ **Trade-off:** CPU is slower, but still functional!

---

## Recommendations

### For Production
- ✅ Use GPU for best performance
- ✅ Monitor GPU memory usage
- ✅ Set up alerts if fallback to CPU happens

### For Development
- ✅ CPU mode is fine for development
- ✅ Test with GPU before production
- ✅ Profile performance on both modes

### For Users
- If you have NVIDIA GPU → Install CUDA → Get 10x speed!
- If no GPU → CPU works, just slower

---

## Summary

**Before (Old):**
- ❌ Requires CUDA, crashes without GPU
- ❌ Not flexible

**Now (New):**
- ✅ Tries CUDA first (fast)
- ✅ Falls back to CPU if needed (slow but works)
- ✅ Automatic, no manual configuration
- ✅ Clear logging of which mode is used

**Priority: CUDA > CPU** (CPU is last resort, not first choice!)
