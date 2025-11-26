# Download All Packages Script
# This will download all required packages to ./downloads folder

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Downloading All Packages" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Create download folder
if (-not (Test-Path "downloads")) {
    New-Item -ItemType Directory -Path "downloads" | Out-Null
    Write-Host "Created downloads folder" -ForegroundColor Green
}

Write-Host "Download location: $(Get-Location)\downloads" -ForegroundColor Yellow
Write-Host ""

# Activate venv
Write-Host "Activating virtual environment..." -ForegroundColor Cyan
& ".\venv\Scripts\Activate.ps1"

# Download packages
Write-Host ""
Write-Host "[1/13] Downloading PyTorch 2.6.0 + CUDA 12.4..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124 --dest ./downloads

Write-Host ""
Write-Host "[2/13] Downloading FastAPI..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download fastapi==0.109.0 --dest ./downloads

Write-Host ""
Write-Host "[3/13] Downloading Uvicorn..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download uvicorn[standard]==0.27.0 --dest ./downloads

Write-Host ""
Write-Host "[4/13] Downloading Websockets..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download websockets==12.0 --dest ./downloads

Write-Host ""
Write-Host "[5/13] Downloading python-multipart..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download python-multipart==0.0.9 --dest ./downloads

Write-Host ""
Write-Host "[6/13] Downloading Transformers..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download transformers==4.36.0 --dest ./downloads

Write-Host ""
Write-Host "[7/13] Downloading Accelerate..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download accelerate --dest ./downloads

Write-Host ""
Write-Host "[8/13] Downloading Librosa..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download librosa==0.10.1 --dest ./downloads

Write-Host ""
Write-Host "[9/13] Downloading Soundfile..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download soundfile==0.12.1 --dest ./downloads

Write-Host ""
Write-Host "[10/13] Downloading NumPy..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download numpy==1.26.3 --dest ./downloads

Write-Host ""
Write-Host "[11/13] Downloading httpx..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download httpx==0.26.0 --dest ./downloads

Write-Host ""
Write-Host "[12/13] Downloading python-dotenv..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download python-dotenv==1.0.1 --dest ./downloads

Write-Host ""
Write-Host "[13/13] Downloading Supabase..." -ForegroundColor Cyan
.\venv\Scripts\pip.exe download supabase --dest ./downloads

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "All packages downloaded successfully!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Downloaded to: $(Get-Location)\downloads" -ForegroundColor Yellow
Write-Host ""
Write-Host "To install from downloads:" -ForegroundColor Cyan
Write-Host "  Run: .\install_from_downloads.ps1" -ForegroundColor White
