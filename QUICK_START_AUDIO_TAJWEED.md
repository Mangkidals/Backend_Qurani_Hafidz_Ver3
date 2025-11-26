# 🚀 Quick Start: Audio Quality & Tajweed Features

**5-Minute Setup Guide**

---

## ✅ STEP 1: Install Audio Dependencies (2-3 minutes)

```powershell
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani
.\venv\Scripts\pip.exe install noisereduce pyrubberband pydub webrtcvad praat-parselmouth pyloudnorm audiomentations
```

**Expected Output:**
```
Successfully installed noisereduce-3.x.x ...
Successfully installed pyloudnorm-0.x.x ...
...
```

---

## ✅ STEP 2: Start Backend (30 seconds)

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Look for These Lines:**
```
[OK] Audio Quality & Enhancement modules loaded
[OK] Tajweed Analysis modules loaded
============================================================
[OK] Whisper model loaded successfully on GPU
============================================================
INFO:     Uvicorn running on http://0.0.0.0:8000
```

---

## ✅ STEP 3: Test Features (1 minute)

### **Test 1: Check Features Availability**

Open browser: **http://localhost:8000**

**Expected JSON:**
```json
{
  "message": "Qurani Recitation API - GPU Accelerated with Audio Quality & Tajweed Analysis",
  "features": {
    "audio_quality_analysis": true,
    "tajweed_detection": true,
    "makharij_analysis": true
  }
}
```

✅ **If you see `true` for all features, SUCCESS!**

---

### **Test 2: WebSocket Connection**

**Use Postman or any WebSocket client:**

1. **Connect to:** `ws://localhost:8000/ws/recite`

2. **Send start message:**
```json
{
  "type": "start",
  "surah": 36,
  "enable_audio_enhancement": true,
  "enable_tajweed_analysis": true
}
```

3. **Expected Response:**
```json
{
  "type": "started",
  "surah": 36,
  "features": {
    "audio_quality_available": true,
    "tajweed_available": true,
    "audio_enhancement": true,
    "tajweed_analysis": true
  }
}
```

✅ **If you see this, all systems GO!**

---

## 🎤 STEP 4: Test with Real Audio (3 minutes)

### **Option A: Test with Flutter App**

1. Start Flutter app
2. Start recording
3. Watch for new WebSocket messages:
   - `audio_quality_alert` - Quality warnings
   - `audio_metrics` - Periodic quality stats
   - `progress` - Now includes `tajweed` and `makharij` fields

### **Option B: Test with Python Script**

```python
import websockets
import asyncio
import json
import base64
import numpy as np

async def test_audio_quality():
    uri = "ws://localhost:8000/ws/recite"
    async with websockets.connect(uri) as websocket:
        # Start session
        await websocket.send(json.dumps({
            "type": "start",
            "surah": 36,
            "enable_audio_enhancement": True,
            "enable_tajweed_analysis": True
        }))
        
        response = await websocket.recv()
        print("Started:", json.loads(response))
        
        # Send dummy audio
        audio = np.random.randn(16000 * 2).astype(np.float32)  # 2 seconds
        audio_bytes = (audio * 32768).astype(np.int16).tobytes()
        audio_b64 = base64.b64encode(audio_bytes).decode()
        
        await websocket.send(json.dumps({
            "type": "audio",
            "data": audio_b64
        }))
        
        # Wait for quality alert
        response = await websocket.recv()
        print("Response:", json.loads(response))

asyncio.run(test_audio_quality())
```

---

## 📊 What to Look For

### **Console Logs (Backend):**

```
🎆 New tartib session for Surah 36
  🎙️ Audio enhancement: enabled
  📖 Tajweed analysis: enabled
  🗣️ Makharij analysis: enabled

⚠️ Audio quality warning: background_noise
   SNR: 8.50 dB, Volume: -25.00 dB

✨ Audio enhanced (noise reduction + normalization)

🎤 Transcription: 'بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ'

📖 Tajweed score: 85.5/100
🗣️ Makharij accuracy: 90.0%
```

### **WebSocket Messages:**

**1. Quality Alert:**
```json
{
  "type": "audio_quality_alert",
  "severity": "high",
  "issue": "background_noise",
  "message": "Suara latar belakang terlalu keras!",
  "recommendations": ["Cari tempat lebih tenang"]
}
```

**2. Progress (Enhanced):**
```json
{
  "type": "progress",
  "ayah": 1,
  "words": [...],
  "audio_quality": {
    "snr_db": 15.5,
    "clarity_score": 82
  },
  "tajweed": {
    "overall_tajweed_score": 85.5,
    "rules_detected": {...}
  },
  "makharij": {
    "accuracy_percentage": 90.0
  }
}
```

---

## 🐛 Troubleshooting

### **Problem: Features show `false`**

**Solution 1: Install dependencies**
```powershell
.\venv\Scripts\pip.exe install noisereduce pyloudnorm praat-parselmouth scipy
```

**Solution 2: Check imports**
```powershell
.\venv\Scripts\python.exe -c "from app.audio import AudioQualityAnalyzer; print('OK')"
.\venv\Scripts\python.exe -c "from app.tajweed import TajweedAnalyzer; print('OK')"
```

---

### **Problem: Import errors**

**Check if scipy installed:**
```powershell
.\venv\Scripts\pip.exe list | Select-String "scipy"
```

**If not installed:**
```powershell
.\venv\Scripts\pip.exe install scipy
```

---

### **Problem: Backend crashes**

**Check Python version:**
```powershell
.\venv\Scripts\python.exe --version
```

**Should be:** Python 3.12.x

**Check logs for errors:**
```
[WARN] Audio quality modules not available: ...
```

This means dependencies missing. Install them!

---

## ✅ Success Criteria

**You're ready when you see:**

1. ✅ Backend starts without errors
2. ✅ Console shows "Audio Quality & Enhancement modules loaded"
3. ✅ Console shows "Tajweed Analysis modules loaded"  
4. ✅ Root endpoint shows `features: {audio_quality_analysis: true}`
5. ✅ WebSocket "started" message shows features available
6. ✅ Audio processing logs show enhancement and Tajweed scores

---

## 🎉 You're Done!

**Your backend now has:**
- ✨ Real-time audio quality analysis
- 🔊 Automatic noise reduction
- 📖 Tajweed rules detection
- 🗣️ Makharij pronunciation analysis
- 🚨 Quality alerts

**You're now running the MOST ADVANCED Quran recitation backend in Indonesia!** 🇮🇩🚀

---

## 📞 Need Help?

**Check full documentation:**
- `AUDIO_TAJWEED_IMPLEMENTATION.md` - Complete implementation details
- `INSTALL_AUDIO_PACKAGES.md` - Detailed installation guide

**Common Issues:**
- Module not found → Install dependencies
- scipy not available → Install scipy first
- Features false → Check pip list

**Everything working?** Start testing with real recitations! 🎤

---

**Total Setup Time:** 5-10 minutes  
**Difficulty:** Easy  
**Result:** Production-ready features ✅
