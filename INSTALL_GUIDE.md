# 🚀 Qurani Hafidz Backend - Installation Guide

## 📋 System Requirements

- **OS:** Windows 10/11 (64-bit)
- **Python:** 3.12.10
- **GPU:** NVIDIA GPU with CUDA support (RTX 3050 or better)
- **CUDA:** 12.4 or compatible
- **RAM:** Minimum 8GB (16GB recommended)
- **Storage:** 5GB free space (for models + dependencies)

---

## 🛠️ Installation Steps

### **Step 1: Install Python 3.12**

1. Download Python 3.12.10 from: https://www.python.org/downloads/
2. During installation:
   - ✅ Check "Add Python to PATH"
   - ✅ Check "Install pip"
3. Verify installation:
   ```powershell
   python --version
   # Should show: Python 3.12.10
   ```

---

### **Step 2: Create Virtual Environment**

```powershell
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani

# Create venv
python -m venv venv

# Activate venv
.\venv\Scripts\activate

# Verify activation (prompt should show "(venv)")
```

---

### **Step 3: Install PyTorch with CUDA 12.4**

**IMPORTANT:** Install PyTorch FIRST before other packages!

```powershell
# Install PyTorch with CUDA 12.4 support
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124

# Verify CUDA is available
python -c "import torch; print(f'CUDA Available: {torch.cuda.is_available()}'); print(f'GPU Device: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"None\"}')"
```

**Expected Output:**
```
CUDA Available: True
GPU Device: NVIDIA GeForce RTX 3050 Laptop GPU
```

**If CUDA not available:**
- Check NVIDIA driver installed
- Check GPU supports CUDA
- Restart computer after driver installation

---

### **Step 4: Install Backend Dependencies**

**Option A: Full Installation (All Packages)**

```powershell
pip install -r requirements.txt
```

**Option B: Minimal Installation (Core Packages Only)**

```powershell
pip install -r requirements-minimal.txt
```

**Wait for installation to complete** (might take 5-10 minutes)

---

### **Step 5: Verify Installation**

```powershell
# Check PyTorch + CUDA
python -c "import torch; print(f'PyTorch Version: {torch.__version__}'); print(f'CUDA Available: {torch.cuda.is_available()}')"

# Check Transformers (HuggingFace)
python -c "import transformers; print(f'Transformers Version: {transformers.__version__}')"

# Check Audio Processing
python -c "import librosa; import soundfile; import noisereduce; print('Audio processing: OK')"

# Check FastAPI
python -c "import fastapi; import uvicorn; print('FastAPI & Uvicorn: OK')"

# Check Supabase
python -c "import supabase; print('Supabase Client: OK')"
```

**All checks should pass without errors!**

---

### **Step 6: Download Whisper Model**

**You should already have the model in:**
```
D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani\app\whisper-base-ar-quran\
```

**Verify model files exist:**
```
📁 whisper-base-ar-quran/
   ├── config.json
   ├── generation_config.json
   ├── merges.txt
   ├── model.safetensors
   ├── preprocessor_config.json
   ├── special_tokens_map.json
   ├── tokenizer_config.json
   ├── tokenizer.json
   └── vocab.json
```

**If model missing,** download from HuggingFace or copy from backup.

---

### **Step 7: Setup Environment Variables**

Create `.env` file in `backend_cuda_qurani/`:

```env
# Supabase Configuration
SUPABASE_URL=https://xqguweftjklmzmrwtqet.supabase.co
SUPABASE_SERVICE_KEY=your_service_key_here

# Whisper Model Path
MODEL_PATH=D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani\app\whisper-base-ar-quran

# Server Configuration
HOST=0.0.0.0
PORT=8000
```

**Get your SUPABASE_SERVICE_KEY from:**
https://supabase.com/dashboard/project/xqguweftjklmzmrwtqet/settings/api

---

### **Step 8: Test Backend**

```powershell
# Make sure venv is activated
.\venv\Scripts\activate

# Start backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Expected Output:**
```
[>] Loading HuggingFace Whisper model...
============================================================
[PC]  CUDA Available: True
[+] GPU Device: NVIDIA GeForce RTX 3050 Laptop GPU
[DISK] CUDA Memory: 4.0 GB
[OK] Using CUDA GPU: cuda:0 (float16)
============================================================
[OK] Whisper model loaded successfully on GPU
[DISK] GPU Memory Allocated: 138.5 MB
============================================================
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

**Backend is ready!** 🎉

---

## 🧪 Testing Backend

### **Test 1: Health Check**

Open browser: http://localhost:8000

**Expected:** JSON response or "Backend is running" message

---

### **Test 2: WebSocket Connection**

From frontend (Flutter app):
1. Start app
2. Click recording button
3. Check backend terminal

**Expected Log:**
```
INFO:     ('192.168.X.X', XXXXX) - "WebSocket /ws/recite" [accepted]
INFO:     connection open
📥 START message: {'type': 'start', 'surah': 1, ...}
📖 Loading verses for Surah 1...
✅ Loaded 7 verses for Surah 1
```

---

### **Test 3: Transcription**

1. Start recording from app
2. Recite Al-Fatihah
3. Check backend log

**Expected:**
```
🎤 Audio received: X bytes
🎯 Transcription: 'بسم الله الرحمن الرحيم'
📝 Word 1/5: matched (similarity: 0.95)
✅ SENT word_feedback to frontend
```

---

## 🔧 Troubleshooting

### **Problem: CUDA Not Available**

**Solution:**
1. Update NVIDIA Driver: https://www.nvidia.com/Download/index.aspx
2. Verify GPU: `nvidia-smi` in terminal
3. Reinstall PyTorch: `pip install torch --upgrade --force-reinstall --index-url https://download.pytorch.org/whl/cu124`

---

### **Problem: Import Error (Module not found)**

**Solution:**
```powershell
# Make sure venv is activated
.\venv\Scripts\activate

# Reinstall specific package
pip install <package-name> --upgrade
```

---

### **Problem: Model Loading Failed**

**Solution:**
1. Check model path in `.env`
2. Verify all model files exist
3. Re-download model if corrupted

---

### **Problem: Port 8000 Already in Use**

**Solution:**
```powershell
# Use different port
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload

# Or kill existing process
netstat -ano | findstr :8000
taskkill /PID <PID_NUMBER> /F
```

---

### **Problem: Supabase Connection Failed**

**Solution:**
1. Check `.env` has correct `SUPABASE_URL` and `SUPABASE_SERVICE_KEY`
2. Test internet connection
3. Verify Supabase project is active

---

## 📦 Package Versions

See `requirements.txt` for complete list.

**Core Packages:**
- Python: 3.12.10
- PyTorch: 2.6.0+cu124
- Transformers: 4.36.0
- FastAPI: 0.109.0
- Uvicorn: 0.27.0
- Supabase: 2.22.0
- Librosa: 0.10.1

---

## 🚀 Running Backend in Production

```powershell
# Without auto-reload (for production)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1

# With log file
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-config logging.conf
```

---

## 📝 Notes

1. **Always activate venv** before running backend
2. **Keep `.env` secure** - don't commit to git
3. **Monitor GPU memory** - close other GPU apps if needed
4. **Use `--reload` flag** in development for auto-reload

---

**Installation Date:** 2025-11-13  
**Status:** ✅ Complete & Tested
