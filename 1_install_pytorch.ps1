# Step 1: Install PyTorch with CUDA support
# Run this first (large download ~2.5GB)

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Step 1: Installing PyTorch + CUDA 12.4" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Download size: ~2.5GB" -ForegroundColor Yellow
Write-Host "Estimated time: 5-10 minutes" -ForegroundColor Yellow
Write-Host ""

.\venv\Scripts\pip.exe install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124

Write-Host ""
Write-Host "✅ PyTorch installation complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Verifying installation..." -ForegroundColor Cyan

.\venv\Scripts\python.exe -c "import torch; print('PyTorch:', torch.__version__); print('CUDA available:', torch.cuda.is_available())"

Write-Host ""
Write-Host "Next step: Run 2_install_dependencies.ps1" -ForegroundColor Yellow
