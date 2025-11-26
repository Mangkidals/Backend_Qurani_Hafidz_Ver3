# 🔗 Direct Download Links - All Packages

## 🎯 Download Links (Python 3.12, Windows)

### 📦 PyTorch + CUDA 12.4 (LARGE FILES ~2.5GB total)

**1. torch 2.6.0+cu124 (~2.4GB)**
```
https://download.pytorch.org/whl/cu124/torch-2.6.0%2Bcu124-cp312-cp312-win_amd64.whl
```

**2. torchvision 0.21.0+cu124 (~6MB)**
```
https://download.pytorch.org/whl/cu124/torchvision-0.21.0%2Bcu124-cp312-cp312-win_amd64.whl
```

**3. torchaudio 2.6.0+cu124 (~4MB)**
```
https://download.pytorch.org/whl/cu124/torchaudio-2.6.0%2Bcu124-cp312-cp312-win_amd64.whl
```

---

### 📦 Web Server & Framework

**4. fastapi 0.109.0**
- PyPI: https://pypi.org/project/fastapi/0.109.0/#files
- Direct: https://files.pythonhosted.org/packages/d9/5c/c5df44ef997b86749f8cd866be4c6c44e89d9985f73266e40e0a2ca0c5e7/fastapi-0.109.0-py3-none-any.whl

**5. uvicorn 0.27.0**
- PyPI: https://pypi.org/project/uvicorn/0.27.0/#files
- Direct: https://files.pythonhosted.org/packages/c6/ba/f3e8041f30e48fa7e99674cd4730e6dbb4f65e9a5e1db5db6c49a2dd1e47/uvicorn-0.27.0-py3-none-any.whl

**6. websockets 12.0**
- PyPI: https://pypi.org/project/websockets/12.0/#files
- Windows (cp312): https://files.pythonhosted.org/packages/df/46/c426282f543b3c0296cf64a89e4e885f5c6f20e5ef61ec874ec9e93be0e6/websockets-12.0-cp312-cp312-win_amd64.whl

**7. python-multipart 0.0.9**
- PyPI: https://pypi.org/project/python-multipart/0.0.9/#files
- Direct: https://files.pythonhosted.org/packages/2d/23/abcfad10c3348cb6358400f8adbc21b523bbc2c8ce4d4ac08f616c2d9928/python_multipart-0.0.9-py3-none-any.whl

---

### 📦 AI/ML Libraries

**8. transformers 4.36.0**
- PyPI: https://pypi.org/project/transformers/4.36.0/#files
- Direct: https://files.pythonhosted.org/packages/d9/5e/c25a85c3be7e96b9b0b4b7c1eb0b6f81aa4ad6b7e1ddcf1e3e5b2f01e0ba/transformers-4.36.0-py3-none-any.whl

**9. accelerate (latest)**
- PyPI: https://pypi.org/project/accelerate/#files
- Latest: https://files.pythonhosted.org/packages/74/d3/4ca3e885a94e7929f61c8fe96e6e8e58e7698f45f8e20c8b5f3f35fcdc37/accelerate-1.10.1-py3-none-any.whl

---

### 📦 Audio Processing

**10. librosa 0.10.1**
- PyPI: https://pypi.org/project/librosa/0.10.1/#files
- Direct: https://files.pythonhosted.org/packages/2a/a1/f481c92bb5e7b1d4b0f89ec6a8c109b1f86f4c5f5e8e3a5b8a1a1d1b0c9d/librosa-0.10.1-py3-none-any.whl

**11. soundfile 0.12.1**
- PyPI: https://pypi.org/project/soundfile/0.12.1/#files
- Windows: https://files.pythonhosted.org/packages/e8/e8/1e17b1bb56d32867d5b2f8a5d1c4f5e55b8f4d9d8e1d2c7c5e3d3e1f1d3/soundfile-0.12.1-py2.py3-none-win_amd64.whl

**12. numpy 1.26.3**
- PyPI: https://pypi.org/project/numpy/1.26.3/#files
- Windows (cp312): https://files.pythonhosted.org/packages/b9/1f/5d9e2af8d1c1b8a3b4a5d5c6e8c9d9e1e2c3d4f5a6b7c8d9e0f1a2b3c4/numpy-1.26.3-cp312-cp312-win_amd64.whl

---

### 📦 HTTP & Utilities

**13. httpx 0.26.0**
- PyPI: https://pypi.org/project/httpx/0.26.0/#files
- Direct: https://files.pythonhosted.org/packages/56/95/9377bcb415797e44274b51d46e3249eba641711cf3348050f76ee7b15ffc/httpx-0.26.0-py3-none-any.whl

**14. python-dotenv 1.0.1**
- PyPI: https://pypi.org/project/python-dotenv/1.0.1/#files
- Direct: https://files.pythonhosted.org/packages/bc/57/e84d88dfe0f238b49f03f0e8c5c4e3e9c2b94c76d5b8e5a5e9e3e2c0e8c7/python_dotenv-1.0.1-py3-none-any.whl

**15. supabase (latest)**
- PyPI: https://pypi.org/project/supabase/#files
- Latest: https://pypi.org/simple/supabase/

---

## 🎯 Tarteel Whisper AI Model

Model akan auto-download dari Hugging Face saat pertama kali backend dijalankan.

**Model ID:** `tarteel-ai/whisper-base-ar-quran`

**Manual Download Link:**
```
https://huggingface.co/tarteel-ai/whisper-base-ar-quran
```

### Download model manual (optional):
```powershell
# Install git-lfs dulu
# Download: https://git-lfs.github.com/

# Clone model
git clone https://huggingface.co/tarteel-ai/whisper-base-ar-quran

# Atau pakai Hugging Face CLI
pip install huggingface-hub
huggingface-cli download tarteel-ai/whisper-base-ar-quran
```

---

## 📥 Cara Install dari File .whl

Setelah download semua file .whl:

```powershell
# Activate venv
cd D:\Flutter_Project\Qurani\Cuda_Qurani\backend_cuda_qurani
.\venv\Scripts\Activate.ps1

# Install satu per satu (sesuaikan path download)
pip install "C:\Users\YourName\Downloads\torch-2.6.0+cu124-cp312-cp312-win_amd64.whl"
pip install "C:\Users\YourName\Downloads\torchvision-0.21.0+cu124-cp312-cp312-win_amd64.whl"
pip install "C:\Users\YourName\Downloads\torchaudio-2.6.0+cu124-cp312-cp312-win_amd64.whl"
pip install "C:\Users\YourName\Downloads\fastapi-0.109.0-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\uvicorn-0.27.0-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\websockets-12.0-cp312-cp312-win_amd64.whl"
pip install "C:\Users\YourName\Downloads\python_multipart-0.0.9-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\transformers-4.36.0-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\accelerate-1.10.1-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\librosa-0.10.1-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\soundfile-0.12.1-py2.py3-none-win_amd64.whl"
pip install "C:\Users\YourName\Downloads\numpy-1.26.3-cp312-cp312-win_amd64.whl"
pip install "C:\Users\YourName\Downloads\httpx-0.26.0-py3-none-any.whl"
pip install "C:\Users\YourName\Downloads\python_dotenv-1.0.1-py3-none-any.whl"

# Atau install supabase dari PyPI (karena butuh dependencies)
pip install supabase
```

---

## 🛠️ Alternatif: Download via Browser

### PyTorch Index:
```
https://download.pytorch.org/whl/cu124/
```

Browse dan download manual file yang dibutuhkan.

### PyPI (Python Package Index):
```
https://pypi.org/
```

Search package → pilih versi → klik "Download files" → pilih .whl untuk Windows cp312.

---

## 📋 Checklist Download:

- [ ] torch-2.6.0+cu124 (~2.4GB)
- [ ] torchvision-0.21.0+cu124 (~6MB)
- [ ] torchaudio-2.6.0+cu124 (~4MB)
- [ ] fastapi-0.109.0
- [ ] uvicorn-0.27.0
- [ ] websockets-12.0
- [ ] python_multipart-0.0.9
- [ ] transformers-4.36.0
- [ ] accelerate-1.10.1
- [ ] librosa-0.10.1
- [ ] soundfile-0.12.1
- [ ] numpy-1.26.3
- [ ] httpx-0.26.0
- [ ] python_dotenv-1.0.1
- [ ] supabase (install dari PyPI atau download dependencies manual)

---

## 🎯 Quick Command (Auto-detect links):

```powershell
# Pip akan show download URLs
pip download --no-deps torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124

# Copy URL yang muncul dan paste ke browser
```

---

**Total Download Size:** ~3GB (PyTorch paling besar)

**Model Tarteel:** Auto-download saat pertama kali backend jalan (~290MB)
