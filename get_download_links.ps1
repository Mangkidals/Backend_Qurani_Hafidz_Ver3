# Script to get direct download links for all packages
# This will show the actual download URLs

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Getting Download Links for All Packages" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Activate venv
Write-Host "Activating virtual environment..." -ForegroundColor Cyan
& ".\venv\Scripts\Activate.ps1"

Write-Host ""
Write-Host "Fetching download URLs..." -ForegroundColor Yellow
Write-Host ""

# Function to get download URL
function Get-DownloadUrl {
    param(
        [string]$Package,
        [string]$IndexUrl = ""
    )
    
    Write-Host "[$Package]" -ForegroundColor Cyan
    
    if ($IndexUrl) {
        $output = .\venv\Scripts\pip.exe download --no-deps $Package --index-url $IndexUrl 2>&1
    } else {
        $output = .\venv\Scripts\pip.exe download --no-deps $Package 2>&1
    }
    
    # Extract URL from output
    $url = $output | Select-String -Pattern "https?://[^\s]+" | ForEach-Object { $_.Matches.Value } | Select-Object -First 1
    
    if ($url) {
        Write-Host "  URL: $url" -ForegroundColor Green
    } else {
        Write-Host "  URL not found (might need to check manually)" -ForegroundColor Yellow
    }
    
    Write-Host ""
}

# Get URLs for PyTorch
Write-Host "=== PyTorch Packages ===" -ForegroundColor Magenta
Get-DownloadUrl "torch==2.6.0" "https://download.pytorch.org/whl/cu124"
Get-DownloadUrl "torchvision==0.21.0" "https://download.pytorch.org/whl/cu124"
Get-DownloadUrl "torchaudio==2.6.0" "https://download.pytorch.org/whl/cu124"

Write-Host "=== Web Server ===" -ForegroundColor Magenta
Get-DownloadUrl "fastapi==0.109.0"
Get-DownloadUrl "uvicorn==0.27.0"
Get-DownloadUrl "websockets==12.0"
Get-DownloadUrl "python-multipart==0.0.9"

Write-Host "=== AI/ML ===" -ForegroundColor Magenta
Get-DownloadUrl "transformers==4.36.0"
Get-DownloadUrl "accelerate"

Write-Host "=== Audio ===" -ForegroundColor Magenta
Get-DownloadUrl "librosa==0.10.1"
Get-DownloadUrl "soundfile==0.12.1"
Get-DownloadUrl "numpy==1.26.3"

Write-Host "=== Others ===" -ForegroundColor Magenta
Get-DownloadUrl "httpx==0.26.0"
Get-DownloadUrl "python-dotenv==1.0.1"
Get-DownloadUrl "supabase"

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "Done! Copy URLs from above" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Tarteel Whisper Model:" -ForegroundColor Yellow
Write-Host "  https://huggingface.co/tarteel-ai/whisper-base-ar-quran" -ForegroundColor White
