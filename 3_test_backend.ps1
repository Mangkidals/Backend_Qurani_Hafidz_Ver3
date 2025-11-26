# Step 3: Test backend
# Run this to verify everything works

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Step 3: Testing Backend" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Test imports
Write-Host "Testing imports..." -ForegroundColor Cyan
.\venv\Scripts\python.exe -c @"
import torch
import torchvision
from transformers import AutoProcessor
from torchvision.ops import nms
import fastapi
import librosa

print('✅ PyTorch:', torch.__version__)
print('✅ torchvision:', torchvision.__version__)
print('✅ CUDA available:', torch.cuda.is_available())
print('✅ transformers imported')
print('✅ nms operator available')
print('✅ FastAPI imported')
print('✅ librosa imported')
print('')
print('🎉 All imports successful!')
"@

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "✅ Backend test PASSED!" -ForegroundColor Green
    Write-Host ""
    Write-Host "Ready to start backend!" -ForegroundColor Green
    Write-Host "Run: python -m backend_cuda_qurani.app.main" -ForegroundColor Yellow
} else {
    Write-Host ""
    Write-Host "❌ Backend test FAILED!" -ForegroundColor Red
    Write-Host "Please check error messages above" -ForegroundColor Red
}
