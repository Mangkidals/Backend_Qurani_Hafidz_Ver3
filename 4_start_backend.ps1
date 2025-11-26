# Quick Start Backend (from backend_cuda_qurani folder)

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Starting Backend Server" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Run with venv Python
.\venv\Scripts\python.exe -m backend_cuda_qurani.app.main

# Alternative: Use uvicorn directly
# .\venv\Scripts\uvicorn.exe backend_cuda_qurani.app.main:app --reload --host 0.0.0.0 --port 8000
