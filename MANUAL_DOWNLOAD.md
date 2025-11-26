# 📦 Manual Download Packages

## 🎯 Download Packages ke Folder Lokal

### 1. Create download folder
```powershell
mkdir downloads
cd downloads
```

---

## 📥 Download PyTorch (CUDA 12.4)

### Download torch, torchvision, torchaudio
```powershell
# Download torch 2.6.0 + CUDA 12.4
pip download torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124 --dest ./pytorch

# Install dari folder lokal
pip install --no-index --find-links=./pytorch torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
```

---

## 📥 Download Dependencies Satu-per-Satu

### FastAPI & Web Server
```powershell
# Download
pip download fastapi==0.109.0 --dest ./fastapi
pip download uvicorn[standard]==0.27.0 --dest ./uvicorn
pip download websockets==12.0 --dest ./websockets
pip download python-multipart==0.0.9 --dest ./multipart

# Install
pip install --no-index --find-links=./fastapi fastapi==0.109.0
pip install --no-index --find-links=./uvicorn uvicorn[standard]==0.27.0
pip install --no-index --find-links=./websockets websockets==12.0
pip install --no-index --find-links=./multipart python-multipart==0.0.9
```

### Transformers & Accelerate
```powershell
# Download
pip download transformers==4.36.0 --dest ./transformers
pip download accelerate --dest ./accelerate

# Install
pip install --no-index --find-links=./transformers transformers==4.36.0
pip install --no-index --find-links=./accelerate accelerate
```

### Audio Processing
```powershell
# Download
pip download librosa==0.10.1 --dest ./librosa
pip download soundfile==0.12.1 --dest ./soundfile
pip download numpy==1.26.3 --dest ./numpy

# Install
pip install --no-index --find-links=./librosa librosa==0.10.1
pip install --no-index --find-links=./soundfile soundfile==0.12.1
pip install --no-index --find-links=./numpy numpy==1.26.3
```

### HTTP & Others
```powershell
# Download
pip download httpx==0.26.0 --dest ./httpx
pip download python-dotenv==1.0.1 --dest ./dotenv
pip download supabase --dest ./supabase

# Install
pip install --no-index --find-links=./httpx httpx==0.26.0
pip install --no-index --find-links=./dotenv python-dotenv==1.0.1
pip install --no-index --find-links=./supabase supabase
```

---

## 🚀 Download SEMUA Dependencies Sekaligus

### Download ke satu folder
```powershell
# Create download folder
mkdir all_packages
cd all_packages

# Download PyTorch
pip download torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124

# Download lainnya
pip download fastapi==0.109.0
pip download uvicorn[standard]==0.27.0
pip download websockets==12.0
pip download python-multipart==0.0.9
pip download transformers==4.36.0
pip download accelerate
pip download librosa==0.10.1
pip download soundfile==0.12.1
pip download numpy==1.26.3
pip download httpx==0.26.0
pip download python-dotenv==1.0.1
pip download supabase

# Install semua
cd ..
pip install --no-index --find-links=./all_packages torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 fastapi==0.109.0 uvicorn[standard]==0.27.0 websockets==12.0 python-multipart==0.0.9 transformers==4.36.0 accelerate librosa==0.10.1 soundfile==0.12.1 numpy==1.26.3 httpx==0.26.0 python-dotenv==1.0.1 supabase
```

---

## 📋 Daftar Lengkap Package + Versi

```txt
# PyTorch (CUDA 12.4)
torch==2.6.0+cu124
torchvision==0.21.0+cu124
torchaudio==2.6.0+cu124

# Web Server
fastapi==0.109.0
uvicorn==0.27.0
websockets==12.0
python-multipart==0.0.9

# AI/ML
transformers==4.36.0
accelerate

# Audio
librosa==0.10.1
soundfile==0.12.1
numpy==1.26.3

# Others
httpx==0.26.0
python-dotenv==1.0.1
supabase
```

---

## 🎯 Command Lengkap (Copy-Paste)

### Download Semua (Windows PowerShell):
```powershell
# Masuk ke backend folder
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani

# Activate venv
.\venv\Scripts\Activate.ps1

# Create download folder
mkdir downloads
cd downloads

# Download PyTorch + dependencies
Write-Host "Downloading PyTorch..." -ForegroundColor Cyan
pip download torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124

Write-Host "Downloading FastAPI..." -ForegroundColor Cyan
pip download fastapi==0.109.0

Write-Host "Downloading Uvicorn..." -ForegroundColor Cyan
pip download uvicorn[standard]==0.27.0

Write-Host "Downloading Websockets..." -ForegroundColor Cyan
pip download websockets==12.0

Write-Host "Downloading Multipart..." -ForegroundColor Cyan
pip download python-multipart==0.0.9

Write-Host "Downloading Transformers..." -ForegroundColor Cyan
pip download transformers==4.36.0

Write-Host "Downloading Accelerate..." -ForegroundColor Cyan
pip download accelerate

Write-Host "Downloading Librosa..." -ForegroundColor Cyan
pip download librosa==0.10.1

Write-Host "Downloading Soundfile..." -ForegroundColor Cyan
pip download soundfile==0.12.1

Write-Host "Downloading NumPy..." -ForegroundColor Cyan
pip download numpy==1.26.3

Write-Host "Downloading httpx..." -ForegroundColor Cyan
pip download httpx==0.26.0

Write-Host "Downloading python-dotenv..." -ForegroundColor Cyan
pip download python-dotenv==1.0.1

Write-Host "Downloading Supabase..." -ForegroundColor Cyan
pip download supabase

Write-Host ""
Write-Host "Done! All packages downloaded to ./downloads" -ForegroundColor Green
```

### Install dari Download:
```powershell
# Masuk ke backend folder (kalau belum)
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani

# Activate venv
.\venv\Scripts\Activate.ps1

# Install dari folder downloads
pip install --no-index --find-links=./downloads torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 fastapi==0.109.0 uvicorn[standard]==0.27.0 websockets==12.0 python-multipart==0.0.9 transformers==4.36.0 accelerate librosa==0.10.1 soundfile==0.12.1 numpy==1.26.3 httpx==0.26.0 python-dotenv==1.0.1 supabase
```

---

## 📝 Alternative: Pakai requirements.txt

### Create requirements file:
```powershell
# Save ini ke requirements_manual.txt
```

```txt
torch==2.6.0
torchvision==0.21.0
torchaudio==2.6.0
fastapi==0.109.0
uvicorn[standard]==0.27.0
websockets==12.0
python-multipart==0.0.9
transformers==4.36.0
accelerate
librosa==0.10.1
soundfile==0.12.1
numpy==1.26.3
httpx==0.26.0
python-dotenv==1.0.1
supabase
```

### Download dari requirements:
```powershell
# Download semua
pip download -r requirements_manual.txt --dest ./downloads

# Install semua
pip install --no-index --find-links=./downloads -r requirements_manual.txt
```

---

## ⚡ Quick Commands (Tanpa Index, Direct Download)

### Single package download + install:
```powershell
# PyTorch
pip download torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
pip install torch-2.6.0+cu124-cp312-cp312-win_amd64.whl

# FastAPI
pip download fastapi==0.109.0
pip install fastapi-0.109.0-py3-none-any.whl

# Transformers
pip download transformers==4.36.0
pip install transformers-4.36.0-py3-none-any.whl
```

---

## 🔍 Check Package URL

Jika ingin tahu URL download spesifik:

```powershell
# Show download URL (tidak download)
pip download --no-deps torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124 --dry-run

# Show info package
pip index versions torch --index-url https://download.pytorch.org/whl/cu124
```

---

## 💡 Tips:

1. **Download di komputer lain (internet cepat)**, copy folder `downloads` ke komputer target
2. **PyTorch file BESAR** (~2.5GB), pastikan ada space
3. **Gunakan `--dest` folder** untuk organize downloads
4. **Install offline** dengan `--no-index --find-links`

---

**Selamat download!** 📦
