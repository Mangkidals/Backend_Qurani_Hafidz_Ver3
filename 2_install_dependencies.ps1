# Step 2: Install other dependencies
# Run this after PyTorch is installed

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Step 2: Installing Other Dependencies" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "This will install:" -ForegroundColor Yellow
Write-Host "  - FastAPI & Uvicorn (Web server)" -ForegroundColor White
Write-Host "  - Transformers (Whisper AI)" -ForegroundColor White
Write-Host "  - Librosa (Audio processing)" -ForegroundColor White
Write-Host "  - Other dependencies" -ForegroundColor White
Write-Host ""

# Install FastAPI and web server
Write-Host "Installing FastAPI and Uvicorn..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe install fastapi==0.109.0 uvicorn[standard]==0.27.0 websockets==12.0 python-multipart==0.0.9

# Install AI/ML libraries
Write-Host ""
Write-Host "Installing Transformers and Accelerate..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe install transformers==4.36.0 accelerate

# Install audio processing
Write-Host ""
Write-Host "Installing Audio libraries..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe install librosa==0.10.1 soundfile==0.12.1 numpy==1.26.3

# Install HTTP client
Write-Host ""
Write-Host "Installing HTTP client..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe install httpx==0.26.0

# Install dotenv
Write-Host ""
Write-Host "Installing python-dotenv..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe install python-dotenv==1.0.1

# Install Supabase client
Write-Host ""
Write-Host "Installing Supabase client..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe install supabase

Write-Host ""
Write-Host "✅ All dependencies installed!" -ForegroundColor Green
Write-Host ""
Write-Host "Next step: Run 3_test_backend.ps1" -ForegroundColor Yellow
