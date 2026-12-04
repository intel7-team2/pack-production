<#
.SYNOPSIS
    Battery Vision AI Station (.venv) 일괄 환경 구축 스크립트
    GTX 1050 (Pascal sm_61, 2GB VRAM) 호환 CUDA PyTorch (cu121) + Ultralytics + OpenCV + MC Protocol
#>
param(
    [switch]$CpuOnly,
    [switch]$SkipWeights
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Battery Vision AI Station Setup (v8.0 / v9 Synced)" -ForegroundColor Cyan
Write-Host " Root: $Root" -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Create virtual environment (.venv with Python 3.12)
$VenvDir = Join-Path $Root ".venv"
$VenvPy  = Join-Path $VenvDir "Scripts\python.exe"
$UvCmd   = Get-Command uv -ErrorAction SilentlyContinue

if (-not (Test-Path $VenvPy)) {
    Write-Host "`n[1/5] Python 3.12 가상환경(.venv) 생성 중..." -ForegroundColor Yellow
    if ($UvCmd) {
        & uv venv $VenvDir --python 3.12
        if ($LASTEXITCODE -ne 0) { throw "uv venv 생성 실패" }
    } else {
        & py -3.12 -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw "py -3.12 -m venv 생성 실패 (Python 3.12 설치 여부를 확인하세요)" }
    }
} else {
    Write-Host "`n[1/5] 기존 .venv 발견: $VenvPy" -ForegroundColor Green
}

# Helper to install packages using uv (fast) or pip
function Invoke-PipInstall {
    param([string[]]$PkgArgs)
    if ($UvCmd) {
        & uv pip install --python $VenvPy @PkgArgs
    } else {
        & $VenvPy -m pip install @PkgArgs
    }
    if ($LASTEXITCODE -ne 0) {
        throw "패키지 설치 실패: $($PkgArgs -join ' ')"
    }
}

# 2. Install PyTorch (CUDA 12.1 for GTX 1050 Pascal sm_61, or CPU)
if ($CpuOnly) {
    Write-Host "`n[2/5] PyTorch (CPU 전용) 설치 중..." -ForegroundColor Yellow
    Invoke-PipInstall @("torch==2.5.1", "torchvision==0.20.1", "--index-url", "https://download.pytorch.org/whl/cpu")
} else {
    Write-Host "`n[2/5] PyTorch CUDA 12.1 (GTX 1050 Pascal sm_61 호환) 설치 중..." -ForegroundColor Yellow
    Write-Host "      * 주의: 최신 cu128은 Pascal(sm_61)을 지원하지 않으므로 torch 2.5.1+cu121을 고정 설치합니다." -ForegroundColor DarkGray
    Invoke-PipInstall @("torch==2.5.1", "torchvision==0.20.1", "--index-url", "https://download.pytorch.org/whl/cu121")
}

# 3. Install project requirements
Write-Host "`n[3/5] requirements.txt 의존성 설치 중..." -ForegroundColor Yellow
Invoke-PipInstall @("-r", (Join-Path $Root "requirements.txt"))

# 4. Verify runtime packages & CUDA kernel execution
Write-Host "`n[4/5] 설치 및 CUDA sm_61 커널 동작 검증 중..." -ForegroundColor Yellow
$ModeFlag = if ($CpuOnly) { "cpu" } else { "gpu" }
$VerifyScript = @'
import sys, torch, cv2, ultralytics, pymcprotocol, fastapi
mode = sys.argv[1] if len(sys.argv) > 1 else "gpu"
print(f"Python      : {sys.version.split()[0]}")
print(f"PyTorch     : {torch.__version__}")
print(f"OpenCV      : {cv2.__version__}")
print(f"Ultralytics : {ultralytics.__version__}")
print(f"FastAPI     : {fastapi.__version__}")
if mode == "gpu":
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU가 감지되지 않았습니다. NVIDIA 드라이버 또는 -CpuOnly 옵션을 확인하세요.")
    name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
    a = torch.randn(16, 16, device="cuda")
    b = torch.randn(16, 16, device="cuda")
    c = (a @ b).sum().item()
    print(f"CUDA GPU    : {name} ({vram_gb:.2f} GB VRAM) | kernel test OK (sum={c:.2f})")
    if vram_gb < 3.5:
        print("VRAM Note   : 3.5GB 미만 GPU 감지 -> train_v1.py가 자동으로 batch=4, workers=2로 조절합니다.")
else:
    print("Mode        : CPU-only verification passed.")
'@

$VerifyScript | & $VenvPy - $ModeFlag
if ($LASTEXITCODE -ne 0) { throw "런타임 검증 실패" }

# 5. Pre-download YOLOv8n base weights
if (-not $SkipWeights) {
    Write-Host "`n[5/5] YOLOv8n 기본 사전학습 가중치 준비 중 (models/pretrained/yolov8n.pt)..." -ForegroundColor Yellow
    $WeightScript = @'
import shutil
from pathlib import Path
from ultralytics import YOLO

dst = Path("models/pretrained/yolov8n.pt")
dst.parent.mkdir(parents=True, exist_ok=True)
if dst.exists():
    print(f"[SKIP] 이미 존재함: {dst}")
else:
    model = YOLO("yolov8n.pt")
    src = Path(getattr(model, "ckpt_path", "yolov8n.pt"))
    if not src.exists():
        src = Path("yolov8n.pt")
    if src.exists():
        shutil.copy2(src, dst)
        if src.resolve() != dst.resolve() and src.parent == Path(".").resolve():
            src.unlink(missing_ok=True)
        print(f"[OK] 저장 완료: {dst} ({dst.stat().st_size / (1024*1024):.2f} MB)")
    else:
        raise FileNotFoundError("yolov8n.pt 다운로드 경로를 찾을 수 없습니다.")
'@
    $WeightScript | & $VenvPy -
    if ($LASTEXITCODE -ne 0) { throw "YOLOv8n 사전학습 가중치 준비 실패" }
} else {
    Write-Host "`n[5/5] -SkipWeights 지정됨: YOLOv8n 다운로드 건너뜀" -ForegroundColor DarkGray
}

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host " 환경 구축 완료! 이제 아래 명령으로 스테이션을 실행할 수 있습니다:" -ForegroundColor Green
Write-Host "   .\run_station.ps1" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Green
