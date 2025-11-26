# ============================================================
# CUDA QURANI BACKEND - AUTO SETUP SCRIPT
# ============================================================
# Jalankan script ini untuk install semua dependencies backend
# Requirements: Python 3.12, CUDA 12.7
# ============================================================

Write-Host "=== CUDA QURANI BACKEND SETUP ===" -ForegroundColor Cyan
Write-Host ""

# 1. CREATE VIRTUAL ENVIRONMENT
Write-Host "[1/4] Creating Python virtual environment..." -ForegroundColor Yellow
python -m venv venv
Write-Host "✓ Virtual environment created" -ForegroundColor Green
Write-Host ""

# 2. ACTIVATE VENV & INSTALL PYTORCH WITH CUDA
Write-Host "[2/4] Installing PyTorch with CUDA 12.7..." -ForegroundColor Yellow
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\pip.exe install torch==2.2.0+cu127 torchvision==0.17.0+cu127 torchaudio==2.2.0+cu127 --index-url https://download.pytorch.org/whl/cu127
Write-Host "✓ PyTorch with CUDA installed" -ForegroundColor Green
Write-Host ""

# 3. INSTALL OTHER DEPENDENCIES
Write-Host "[3/4] Installing other dependencies..." -ForegroundColor Yellow
.\venv\Scripts\pip.exe install fastapi==0.109.0
.\venv\Scripts\pip.exe install uvicorn[standard]==0.27.0
.\venv\Scripts\pip.exe install websockets==12.0
.\venv\Scripts\pip.exe install python-multipart==0.0.9
.\venv\Scripts\pip.exe install transformers==4.36.0
.\venv\Scripts\pip.exe install librosa==0.10.1
.\venv\Scripts\pip.exe install soundfile==0.12.1
.\venv\Scripts\pip.exe install numpy==1.26.3
.\venv\Scripts\pip.exe install httpx==0.26.0
.\venv\Scripts\pip.exe install python-dotenv==1.0.1
Write-Host "✓ All dependencies installed" -ForegroundColor Green
Write-Host ""

# 4. DOWNLOAD WHISPER MODEL
Write-Host "[4/4] Downloading Whisper model (tarteel-ai/whisper-base-ar-quran)..." -ForegroundColor Yellow
.\venv\Scripts\python.exe -c "from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor; model = AutoModelForSpeechSeq2Seq.from_pretrained('tarteel-ai/whisper-base-ar-quran'); processor = AutoProcessor.from_pretrained('tarteel-ai/whisper-base-ar-quran'); model.save_pretrained('./app/whisper-base-ar-quran'); processor.save_pretrained('./app/whisper-base-ar-quran'); print('Model saved to ./app/whisper-base-ar-quran')"
Write-Host "✓ Whisper model downloaded" -ForegroundColor Green
Write-Host ""

# DONE
Write-Host "=== SETUP COMPLETE ===" -ForegroundColor Green
Write-Host ""
Write-Host "To start the backend, run:" -ForegroundColor Cyan
Write-Host "  .\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000" -ForegroundColor White
Write-Host ""
