# 📦 Install Audio Quality & Tajweed Packages

## ✅ Already Installed (Keep These - NEWER versions!)

Your environment has **NEWER** versions than requirements.txt. **DO NOT DOWNGRADE!**

| Package | Installed | Was in txt | Status |
|---------|-----------|------------|--------|
| torch | **2.6.0+cu124** | 2.2.0+cu127 | ✅ NEWER! Keep it |
| torchaudio | **2.6.0+cu124** | 2.2.0+cu127 | ✅ NEWER! Keep it |
| torchvision | **0.21.0+cu124** | 0.17.0+cu127 | ✅ NEWER! Keep it |
| scipy | **1.16.2** | 1.11.4 | ✅ NEWER! Keep it |
| numpy | 1.26.3 | 1.26.3 | ✅ Match |
| librosa | 0.10.1 | 0.10.1 | ✅ Match |
| soundfile | 0.12.1 | 0.12.1 | ✅ Match |
| scikit-learn | 1.7.2 | Not listed | ✅ Already installed |
| httpx | 0.26.0 | 0.26.0 | ✅ Match |
| fastapi | 0.109.0 | 0.109.0 | ✅ Match |
| uvicorn | 0.27.0 | 0.27.0 | ✅ Match |

## ❌ Missing Packages (Need to Install)

These 7 packages are NEW for Audio Quality & Tajweed features:

### 1. noisereduce
- **Purpose**: Advanced noise reduction for better transcription
- **Use**: Remove background noise before Whisper processing

### 2. pyrubberband
- **Purpose**: Audio time stretching and pitch shifting
- **Use**: Advanced audio manipulation (optional for now)

### 3. pydub
- **Purpose**: Simple audio manipulation
- **Use**: Audio format conversion, slicing, effects

### 4. webrtcvad
- **Purpose**: Enhanced Voice Activity Detection
- **Use**: Better detection than basic VAD, alternative to Silero

### 5. praat-parselmouth
- **Purpose**: Formant analysis (linguistic)
- **Use**: **CRITICAL for Makharij (pronunciation points) detection**

### 6. pyloudnorm
- **Purpose**: Audio loudness normalization (EBU R128 standard)
- **Use**: Normalize volume for consistent recognition

### 7. audiomentations
- **Purpose**: Audio augmentation library
- **Use**: Data augmentation for testing/training (optional)

---

## 🚀 Installation Commands

### Option 1: Install All at Once (Recommended)
```powershell
# Navigate to backend directory
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani

# Activate virtual environment
.\venv\Scripts\Activate.ps1

# Install all missing packages
.\venv\Scripts\pip.exe install noisereduce pyrubberband pydub webrtcvad praat-parselmouth pyloudnorm audiomentations
```

### Option 2: Install One by One
```powershell
# Navigate and activate first
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani
.\venv\Scripts\Activate.ps1

# Install individually
.\venv\Scripts\pip.exe install noisereduce
.\venv\Scripts\pip.exe install pyrubberband
.\venv\Scripts\pip.exe install pydub
.\venv\Scripts\pip.exe install webrtcvad
.\venv\Scripts\pip.exe install praat-parselmouth
.\venv\Scripts\pip.exe install pyloudnorm
.\venv\Scripts\pip.exe install audiomentations
```

### Option 3: From requirements.txt (Install missing only)
```powershell
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani
.\venv\Scripts\Activate.ps1
.\venv\Scripts\pip.exe install -r requirements.txt
```
*Note: This will skip already installed packages automatically*

---

## 🧪 Test Installation

After installation, test that packages can be imported:

```powershell
# Test imports
.\venv\Scripts\python.exe -c "import noisereduce; print('✅ noisereduce OK')"
.\venv\Scripts\python.exe -c "import pyrubberband; print('✅ pyrubberband OK')"
.\venv\Scripts\python.exe -c "import pydub; print('✅ pydub OK')"
.\venv\Scripts\python.exe -c "import webrtcvad; print('✅ webrtcvad OK')"
.\venv\Scripts\python.exe -c "import parselmouth; print('✅ praat-parselmouth OK')"
.\venv\Scripts\python.exe -c "import pyloudnorm; print('✅ pyloudnorm OK')"
.\venv\Scripts\python.exe -c "import audiomentations; print('✅ audiomentations OK')"
```

---

## 📊 Estimated Install Time & Size

| Package | Size | Time | Notes |
|---------|------|------|-------|
| noisereduce | ~5 MB | 30s | Pure Python |
| pyrubberband | ~10 MB | 45s | Needs rubberband binary |
| pydub | ~2 MB | 10s | Very light |
| webrtcvad | ~3 MB | 15s | C extension |
| praat-parselmouth | ~15 MB | 60s | Large, includes Praat |
| pyloudnorm | ~5 MB | 20s | Pure Python |
| audiomentations | ~8 MB | 30s | Pure Python |
| **TOTAL** | **~50 MB** | **~3-4 min** | Fast SSD |

---

## ⚠️ Potential Issues & Solutions

### Issue 1: pyrubberband requires rubberband binary
**Error**: `OSError: cannot load library 'rubberband'`

**Solution (Windows)**:
```powershell
# Download rubberband DLL from:
# https://breakfastquay.com/rubberband/
# Or use conda: conda install -c conda-forge rubberband
```

**Alternative**: Skip pyrubberband for now (not critical)

### Issue 2: praat-parselmouth build errors
**Error**: `Microsoft Visual C++ 14.0 or greater is required`

**Solution**:
- Install Visual Studio Build Tools
- Or use pre-built wheel from unofficial repo

**Alternative**: Build it on Linux/Mac is easier

### Issue 3: webrtcvad compilation errors
**Error**: `error: Microsoft Visual C++ 14.0 is required`

**Solution**:
- Install Visual Studio Build Tools (C++ workload)
- Or download pre-compiled wheel

---

## 🎯 Priority Installation Order

If you want to install gradually:

### **Phase 1: Critical (Install First)**
1. ✅ noisereduce - Core feature
2. ✅ pyloudnorm - Audio normalization
3. ✅ pydub - Audio manipulation

### **Phase 2: Important**
4. ✅ webrtcvad - Better VAD
5. ✅ praat-parselmouth - Makharij detection

### **Phase 3: Optional**
6. ⚪ audiomentations - Testing only
7. ⚪ pyrubberband - Advanced features

---

## ✅ Summary

- **DO NOT reinstall**: PyTorch, scipy, numpy, librosa (your versions are NEWER!)
- **NEED to install**: 7 new packages (~50 MB, 3-4 minutes)
- **Recommended**: Install all at once with Option 1
- **After install**: Run test imports to verify

Ready to proceed? Choose one of the installation options above! 🚀
