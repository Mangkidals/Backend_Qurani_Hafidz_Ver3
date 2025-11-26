# Install All Packages from Downloads Folder
# Run this after download_all.ps1

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Installing from Downloads Folder" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check if downloads folder exists
if (-not (Test-Path "downloads")) {
    Write-Host "Error: downloads folder not found!" -ForegroundColor Red
    Write-Host "Please run download_all.ps1 first" -ForegroundColor Yellow
    exit 1
}

# Count files in downloads
$fileCount = (Get-ChildItem "downloads" -File).Count
Write-Host "Found $fileCount package files in downloads folder" -ForegroundColor Green
Write-Host ""

# Activate venv
Write-Host "Activating virtual environment..." -ForegroundColor Cyan
& ".\venv\Scripts\Activate.ps1"

# Install packages
Write-Host ""
Write-Host "Installing all packages from downloads..." -ForegroundColor Cyan
Write-Host ""

.\venv\Scripts\pip.exe install --no-index --find-links=./downloads `
    torch==2.6.0 `
    torchvision==0.21.0 `
    torchaudio==2.6.0 `
    fastapi==0.109.0 `
    uvicorn[standard]==0.27.0 `
    websockets==12.0 `
    python-multipart==0.0.9 `
    transformers==4.36.0 `
    accelerate `
    librosa==0.10.1 `
    soundfile==0.12.1 `
    numpy==1.26.3 `
    httpx==0.26.0 `
    python-dotenv==1.0.1 `
    supabase

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "Installation completed successfully!" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "Next step: Run .\3_test_backend.ps1" -ForegroundColor Yellow
} else {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Red
    Write-Host "Installation failed!" -ForegroundColor Red
    Write-Host "========================================" -ForegroundColor Red
}
