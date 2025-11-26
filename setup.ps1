# Qurani Backend Setup Script
# Run this script to set up the backend environment

Write-Host "🕌 Qurani Hafidz Backend Setup" -ForegroundColor Green
Write-Host "================================" -ForegroundColor Green
Write-Host ""

# Check Python version
Write-Host "Checking Python version..." -ForegroundColor Yellow
$pythonVersion = py -3.12 --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Python 3.12 not found. Please install Python 3.12+" -ForegroundColor Red
    exit 1
}
Write-Host "✓ $pythonVersion" -ForegroundColor Green
Write-Host ""

# Create virtual environment
Write-Host "Creating virtual environment..." -ForegroundColor Yellow
if (Test-Path "venv") {
    Write-Host "Virtual environment already exists, skipping..." -ForegroundColor Cyan
} else {
    py -3.12 -m venv venv
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ Virtual environment created" -ForegroundColor Green
    } else {
        Write-Host "❌ Failed to create virtual environment" -ForegroundColor Red
        exit 1
    }
}
Write-Host ""

# Activate virtual environment
Write-Host "Activating virtual environment..." -ForegroundColor Yellow
& .\venv\Scripts\Activate.ps1

# Install PyTorch with CUDA
Write-Host "Installing PyTorch with CUDA 12.7 support..." -ForegroundColor Yellow
Write-Host "(This may take a few minutes)" -ForegroundColor Cyan
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu127
if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ PyTorch installed" -ForegroundColor Green
} else {
    Write-Host "❌ Failed to install PyTorch" -ForegroundColor Red
    exit 1
}
Write-Host ""

# Install other requirements
Write-Host "Installing other dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt
if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ Dependencies installed" -ForegroundColor Green
} else {
    Write-Host "❌ Failed to install dependencies" -ForegroundColor Red
    exit 1
}
Write-Host ""

# Check for .env file
if (!(Test-Path ".env")) {
    Write-Host "Creating .env file from template..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "✓ .env file created" -ForegroundColor Green
    Write-Host "⚠️  Please edit .env with your Supabase credentials" -ForegroundColor Yellow
} else {
    Write-Host ".env file already exists" -ForegroundColor Cyan
}
Write-Host ""

# Verify GPU
Write-Host "Checking GPU availability..." -ForegroundColor Yellow
$gpuCheck = python -c "import torch; print('GPU Available:', torch.cuda.is_available()); print('Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
Write-Host $gpuCheck -ForegroundColor Cyan
Write-Host ""

Write-Host "================================" -ForegroundColor Green
Write-Host "✓ Setup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "To start the server, run:" -ForegroundColor Yellow
Write-Host "  uvicorn app.main:app --reload --host 0.0.0.0 --port 8000" -ForegroundColor Cyan
Write-Host ""
Write-Host "Then visit: http://localhost:8000" -ForegroundColor Yellow
