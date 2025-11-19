# Install Backend on Ubuntu 22.04 (CPU Only - Python 3.10.12)

## Prerequisites
```bash
# Update system
sudo apt update

# Install Python dependencies
sudo apt install python3-pip python3-venv python3-dev build-essential

# Install audio libraries
sudo apt install libsndfile1 ffmpeg portaudio19-dev
```

## Step 1: Setup Virtual Environment
```bash
cd ~/qurani/backend_cuda_qurani_1

# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip setuptools wheel
```

## Step 2: Install PyTorch (CPU Version)
```bash
# Install PyTorch CPU-only for Python 3.10
pip install torch==2.1.2 torchvision==0.16.2 torchaudio==2.1.2 --index-url https://download.pytorch.org/whl/cpu
```

## Step 3: Install Core Dependencies
```bash
# Install FastAPI and web framework
pip install fastapi==0.109.0 uvicorn==0.27.0 starlette==0.35.1 python-multipart==0.0.9

# Install HTTP and async libraries
pip install httpx==0.26.0 websockets==12.0 anyio==4.2.0

# Install Supabase client
pip install supabase==2.3.4

# Install Transformers for Whisper
pip install transformers==4.36.0 accelerate==0.25.0 safetensors==0.4.1

# Install audio processing libraries
pip install librosa==0.10.1 soundfile==0.12.1 noisereduce==3.0.0 webrtcvad==2.0.10

# Install scientific computing
pip install numpy==1.26.4 scipy==1.11.4 scikit-learn==1.3.2

# Install utilities
pip install python-dotenv==1.0.0 pydantic==2.5.3 PyJWT==2.8.0 requests==2.31.0 tqdm==4.66.1
```

## Step 4: Verify Installation
```bash
# Check PyTorch
python -c "import torch; print(f'PyTorch Version: {torch.__version__}')"
python -c "import torch; print(f'CUDA Available: {torch.cuda.is_available()}')"

# Check Transformers
python -c "import transformers; print(f'Transformers Version: {transformers.__version__}')"

# Check FastAPI
python -c "import fastapi; print(f'FastAPI Version: {fastapi.__version__}')"
```

## Step 5: Setup Environment Variables
```bash
# Create .env file
nano .env

# Add the following:
SUPABASE_URL=your_supabase_url_here
SUPABASE_SERVICE_KEY=your_service_key_here
MODEL_PATH=/home/qurani/qurani/backend_cuda_qurani_1/app/whisper-base-ar-quran
```

## Step 6: Download Whisper Model
```bash
# Make sure you have the whisper model in:
# ~/qurani/backend_cuda_qurani_1/app/whisper-base-ar-quran/
```

## Step 7: Run Backend
```bash
# Make sure virtual environment is activated
source venv/bin/activate

# Run the backend
cd ~/qurani/backend_cuda_qurani_1
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Troubleshooting

### If you get "torch not found" error:
```bash
pip uninstall torch torchvision torchaudio
pip install torch==2.1.2 torchvision==0.16.2 torchaudio==2.1.2 --index-url https://download.pytorch.org/whl/cpu
```

### If you get audio library errors:
```bash
sudo apt install libsndfile1-dev libportaudio2 libportaudiocpp0 portaudio19-dev ffmpeg
pip install soundfile librosa
```

### If you get "module not found" errors:
```bash
# Activate venv first
source venv/bin/activate

# Then install missing package
pip install <package_name>
```

### Memory Issues on CPU:
The CPU version will be slower than GPU. Consider:
- Using smaller audio chunks
- Reducing batch size in processing
- Increasing timeout values if needed

## Performance Notes
- **CPU processing is significantly slower than GPU**
- Expect 5-10x longer processing time for audio transcription
- Consider using a GPU-enabled server for production
- For development/testing, CPU is acceptable

## Next Steps
1. Test the backend with a simple audio file
2. Check WebSocket connection from Flutter app
3. Monitor CPU usage during processing
4. Adjust timeout settings if needed
