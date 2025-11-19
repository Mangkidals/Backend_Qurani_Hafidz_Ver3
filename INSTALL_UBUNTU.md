# 🐧 Qurani Hafidz Backend - Ubuntu Installation Guide

## 📋 System Requirements

- **OS:** Ubuntu 20.04 LTS / 22.04 LTS / 24.04 LTS
- **Python:** 3.12.x
- **GPU:** NVIDIA GPU with CUDA support (RTX 3050 or better)
- **CUDA:** 12.4 or compatible
- **cuDNN:** 8.9.x or compatible
- **RAM:** Minimum 8GB (16GB recommended)
- **Storage:** 6GB free space (for system deps + models + packages)

---

## 🛠️ Installation Steps

### **Step 0: Update System**

```bash
sudo apt update && sudo apt upgrade -y
```

---

### **Step 1: Install System Dependencies**

#### **A. Build Tools & Development Headers**

```bash
sudo apt install -y \
    build-essential \
    git \
    wget \
    curl \
    software-properties-common \
    pkg-config
```

#### **B. Python 3.12 & Development Headers**

```bash
# Add deadsnakes PPA (for Python 3.12)
sudo add-apt-repository ppa:deadsnakes/ppa -y
sudo apt update

# Install Python 3.12
sudo apt install -y \
    python3.12 \
    python3.12-dev \
    python3.12-venv \
    python3-pip

# Verify installation
python3.12 --version
# Should show: Python 3.12.x
```

#### **C. Audio Processing Libraries (CRITICAL!)**

```bash
sudo apt install -y \
    libsndfile1 \
    libsndfile1-dev \
    ffmpeg \
    libavcodec-extra \
    libportaudio2 \
    portaudio19-dev \
    libffi-dev \
    libssl-dev \
    libbz2-dev \
    libreadline-dev \
    libsqlite3-dev \
    libncurses5-dev \
    libncursesw5-dev \
    xz-utils \
    tk-dev \
    liblzma-dev
```

**Why:** `librosa`, `soundfile`, `audiomentations` need these libraries.

#### **D. Additional Dependencies**

```bash
sudo apt install -y \
    libjpeg-dev \
    zlib1g-dev \
    libpng-dev \
    libfreetype6-dev
```

**Why:** `matplotlib`, `pillow` need these for image/plot rendering.

---

### **Step 2: Install NVIDIA Driver + CUDA Toolkit**

#### **A. Check if GPU Detected**

```bash
lspci | grep -i nvidia
# Should show: NVIDIA GeForce RTX 3050 or your GPU model
```

#### **B. Install NVIDIA Driver**

```bash
# Check recommended driver
ubuntu-drivers devices

# Install recommended driver (usually nvidia-driver-XXX)
sudo ubuntu-drivers autoinstall

# Or install specific version
sudo apt install -y nvidia-driver-550  # Adjust version

# Reboot to load driver
sudo reboot
```

After reboot:

```bash
# Verify driver installed
nvidia-smi

# Should show GPU info + CUDA version
```

#### **C. Install CUDA 12.4 Toolkit**

```bash
# Download CUDA 12.4 installer
wget https://developer.download.nvidia.com/compute/cuda/12.4.0/local_installers/cuda_12.4.0_550.54.14_linux.run

# Install CUDA (without driver, we already installed it)
sudo sh cuda_12.4.0_550.54.14_linux.run --silent --toolkit --override

# Add to PATH
echo 'export PATH=/usr/local/cuda-12.4/bin:$PATH' >> ~/.bashrc
echo 'export LD_LIBRARY_PATH=/usr/local/cuda-12.4/lib64:$LD_LIBRARY_PATH' >> ~/.bashrc
source ~/.bashrc

# Verify CUDA installation
nvcc --version
# Should show: Cuda compilation tools, release 12.4
```

#### **D. Install cuDNN (Optional but Recommended)**

```bash
# Download cuDNN from NVIDIA (requires account)
# https://developer.nvidia.com/cudnn

# Extract and install
tar -xvf cudnn-linux-x86_64-8.9.x.x_cuda12-archive.tar.xz
sudo cp cudnn-*-archive/include/cudnn*.h /usr/local/cuda/include 
sudo cp -P cudnn-*-archive/lib/libcudnn* /usr/local/cuda/lib64 
sudo chmod a+r /usr/local/cuda/include/cudnn*.h /usr/local/cuda/lib64/libcudnn*
```

---

### **Step 3: Setup Project**

```bash
# Navigate to project directory
cd /home/your_username/projects/qurani-hafidz/backend

# Create virtual environment with Python 3.12
python3.12 -m venv venv

# Activate venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip setuptools wheel
```

---

### **Step 4: Install PyTorch with CUDA 12.4**

**IMPORTANT:** Install PyTorch FIRST!

```bash
# Install PyTorch with CUDA 12.4 support
pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124

# Verify CUDA is available
python3 -c "import torch; print(f'CUDA Available: {torch.cuda.is_available()}'); print(f'GPU Device: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"None\"}')"
```

**Expected Output:**
```
CUDA Available: True
GPU Device: NVIDIA GeForce RTX 3050 Laptop GPU
```

**If CUDA not available:**
- Check `nvidia-smi` works
- Check CUDA toolkit installed: `nvcc --version`
- Check LD_LIBRARY_PATH includes CUDA lib64
- Reinstall PyTorch

---

### **Step 5: Install Backend Dependencies**

#### **Option A: Full Installation (Recommended)**

```bash
pip install -r requirements.txt
```

#### **Option B: Minimal Installation**

```bash
pip install -r requirements-minimal.txt
```

**Wait 5-10 minutes for installation...**

#### **Common Installation Issues:**

**If `soundfile` fails:**
```bash
sudo apt install libsndfile1-dev
pip install soundfile
```

**If `librosa` fails:**
```bash
sudo apt install ffmpeg libavcodec-extra
pip install librosa
```

**If `numba` fails:**
```bash
pip install numba --no-cache-dir
```

---

### **Step 6: Verify Installation**

```bash
# Activate venv if not already
source venv/bin/activate

# Check PyTorch + CUDA
python3 -c "import torch; print(f'PyTorch: {torch.__version__}'); print(f'CUDA: {torch.cuda.is_available()}')"

# Check Transformers
python3 -c "import transformers; print(f'Transformers: {transformers.__version__}')"

# Check Audio Processing
python3 -c "import librosa; import soundfile; import noisereduce; print('Audio: OK')"

# Check FastAPI
python3 -c "import fastapi; import uvicorn; print('FastAPI: OK')"

# Check Supabase
python3 -c "from supabase import create_client; print('Supabase: OK')"
```

**All checks should pass!**

---

### **Step 7: Setup Environment Variables**

```bash
# Create .env file
nano .env

# Or use echo
cat > .env << 'EOF'
# Supabase Configuration
SUPABASE_URL=https://xqguweftjklmzmrwtqet.supabase.co
SUPABASE_SERVICE_KEY=your_service_key_here

# Whisper Model Path
MODEL_PATH=/home/your_username/projects/qurani-hafidz/backend/app/whisper-base-ar-quran

# Server Configuration
HOST=0.0.0.0
PORT=8000
EOF
```

---

### **Step 8: Download Whisper Model**

```bash
# Create model directory
mkdir -p app/whisper-base-ar-quran

# Option 1: Copy from Windows backup
scp -r user@windows-pc:/path/to/whisper-base-ar-quran/* app/whisper-base-ar-quran/

# Option 2: Download from HuggingFace (if available)
# git lfs clone https://huggingface.co/your-model-repo app/whisper-base-ar-quran

# Verify model files
ls -lh app/whisper-base-ar-quran/
# Should show: config.json, model.safetensors, tokenizer files, etc.
```

---

### **Step 9: Run Backend**

```bash
# Activate venv
source venv/bin/activate

# Start backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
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
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

---

## 🔧 Ubuntu-Specific Configuration

### **Auto-Start Backend on Boot (systemd)**

```bash
# Create systemd service
sudo nano /etc/systemd/system/qurani-backend.service
```

**Service file:**
```ini
[Unit]
Description=Qurani Hafidz Backend
After=network.target

[Service]
Type=simple
User=your_username
WorkingDirectory=/home/your_username/projects/qurani-hafidz/backend
Environment="PATH=/home/your_username/projects/qurani-hafidz/backend/venv/bin"
ExecStart=/home/your_username/projects/qurani-hafidz/backend/venv/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Enable & start service:**
```bash
sudo systemctl daemon-reload
sudo systemctl enable qurani-backend
sudo systemctl start qurani-backend

# Check status
sudo systemctl status qurani-backend

# View logs
journalctl -u qurani-backend -f
```

---

### **Firewall Configuration**

```bash
# Allow port 8000
sudo ufw allow 8000/tcp

# Check firewall status
sudo ufw status
```

---

### **Nginx Reverse Proxy (Optional)**

```bash
# Install nginx
sudo apt install nginx -y

# Configure reverse proxy
sudo nano /etc/nginx/sites-available/qurani-backend
```

**Nginx config:**
```nginx
server {
    listen 80;
    server_name your_domain.com;  # Or IP address

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

**Enable site:**
```bash
sudo ln -s /etc/nginx/sites-available/qurani-backend /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

---

## 🔄 Key Differences: Windows vs Ubuntu

| Aspect | Windows | Ubuntu |
|--------|---------|--------|
| **Python Command** | `python` | `python3.12` or `python3` |
| **Venv Activate** | `.\venv\Scripts\activate` | `source venv/bin/activate` |
| **System Deps** | Not needed | `apt install` required |
| **CUDA Install** | NVIDIA installer | Manual CUDA toolkit |
| **Path Separator** | `\` backslash | `/` forward slash |
| **Line Endings** | CRLF | LF |
| **Service Management** | Task Scheduler | systemd |
| **Firewall** | Windows Defender | ufw/iptables |

---

## 📦 Package Differences

### **Same requirements.txt for Both!**

**Good news:** The `requirements.txt` generated from Windows **WORKS ON UBUNTU** too!

**Why:**
- Python packages are cross-platform
- PyTorch builds are platform-specific but same version works
- No Windows-specific packages in list

**Only difference:**
- **Windows:** System dependencies come with installers
- **Ubuntu:** Must install system libraries via `apt`

---

## 🧪 Testing on Ubuntu

### **Test 1: GPU Check**
```bash
nvidia-smi
python3 -c "import torch; print(torch.cuda.is_available())"
```

### **Test 2: Audio Processing**
```bash
python3 -c "import librosa; y, sr = librosa.load('/path/to/test.wav'); print(f'Loaded {len(y)} samples at {sr}Hz')"
```

### **Test 3: Backend Health**
```bash
curl http://localhost:8000
# Or from another machine:
curl http://YOUR_SERVER_IP:8000
```

### **Test 4: WebSocket Connection**
```bash
# From Flutter app, update IP to Ubuntu server IP
# app_config.dart:
# static const String websocketUrl = 'ws://UBUNTU_IP:8000/ws/recite';
```

---

## 🚨 Troubleshooting Ubuntu

### **Problem: "No module named '_soundfile'"**

```bash
sudo apt install libsndfile1 libsndfile1-dev
pip install soundfile --force-reinstall
```

---

### **Problem: "CUDA out of memory"**

```bash
# Check GPU memory usage
nvidia-smi

# Free up GPU memory
sudo fuser -v /dev/nvidia*
kill -9 <PID_OF_PROCESS>

# Or reduce batch size in code
```

---

### **Problem: "Permission denied" on port 8000**

```bash
# Use port > 1024 (no sudo needed)
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8080

# Or allow port 8000
sudo setcap 'cap_net_bind_service=+ep' $(which python3.12)
```

---

### **Problem: "libcudnn.so.8: cannot open shared object file"**

```bash
# Install cuDNN or add to library path
export LD_LIBRARY_PATH=/usr/local/cuda-12.4/lib64:$LD_LIBRARY_PATH

# Make permanent
echo 'export LD_LIBRARY_PATH=/usr/local/cuda-12.4/lib64:$LD_LIBRARY_PATH' >> ~/.bashrc
source ~/.bashrc
```

---

## 💡 Ubuntu Production Tips

### **1. Use Screen/Tmux for Persistent Sessions**

```bash
# Install tmux
sudo apt install tmux

# Start backend in tmux
tmux new -s qurani-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# Detach: Ctrl+B then D
# Reattach: tmux attach -t qurani-backend
```

### **2. Monitor GPU Usage**

```bash
# Install nvidia-htop for better view
pip install nvidia-htop
nvidia-htop

# Or use watch
watch -n 1 nvidia-smi
```

### **3. Setup Log Rotation**

```bash
sudo nano /etc/logrotate.d/qurani-backend
```

```
/home/your_username/projects/qurani-hafidz/backend/logs/*.log {
    daily
    rotate 7
    compress
    delaycompress
    notifempty
    create 0640 your_username your_username
}
```

---

## ✅ Ubuntu Installation Checklist

- [ ] Ubuntu 20.04+ installed
- [ ] System updated (`apt update && upgrade`)
- [ ] Build tools installed
- [ ] Python 3.12 installed
- [ ] Audio libraries installed (`libsndfile1`, `ffmpeg`)
- [ ] NVIDIA driver installed (`nvidia-smi` works)
- [ ] CUDA 12.4 toolkit installed (`nvcc --version`)
- [ ] Virtual environment created
- [ ] PyTorch with CUDA installed
- [ ] All packages from requirements.txt installed
- [ ] `.env` file configured
- [ ] Whisper model downloaded
- [ ] Backend starts without errors
- [ ] GPU detected by PyTorch
- [ ] Firewall configured (port 8000 open)
- [ ] (Optional) systemd service configured
- [ ] (Optional) Nginx reverse proxy setup

---

**Installation Date:** 2025-11-13  
**Tested On:** Ubuntu 22.04 LTS  
**Status:** ✅ Ready for Production
