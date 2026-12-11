<#
.SYNOPSIS
    Battery Vision V2 Station (.venv) 환경 구축 스크립트
    V2(측면 뚜껑)는 AI를 쓰지 않으므로 PyTorch/Ultralytics/GPU가 필요 없습니다.
#>
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Battery Vision V2 Station Setup" -ForegroundColor Cyan
Write-Host " Root: $Root" -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan

$VenvDir = Join-Path $Root ".venv"
$VenvPy  = Join-Path $VenvDir "Scripts\python.exe"
$UvCmd   = Get-Command uv -ErrorAction SilentlyContinue

if (-not (Test-Path $VenvPy)) {
    Write-Host "`n[1/3] Python 3.12 가상환경(.venv) 생성 중..." -ForegroundColor Yellow
    if ($UvCmd) {
        & uv venv $VenvDir --python 3.12
        if ($LASTEXITCODE -ne 0) { throw "uv venv 생성 실패" }
    } else {
        & py -3.12 -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw "py -3.12 -m venv 생성 실패 (Python 3.12 설치 여부를 확인하세요)" }
    }
} else {
    Write-Host "`n[1/3] 기존 .venv 발견: $VenvPy" -ForegroundColor Green
}

Write-Host "`n[2/3] 패키지 설치 중 (requirements.txt)..." -ForegroundColor Yellow
if ($UvCmd) {
    & uv pip install --python $VenvPy -r requirements.txt
} else {
    & $VenvPy -m pip install -r requirements.txt
}
if ($LASTEXITCODE -ne 0) { throw "패키지 설치 실패" }

Write-Host "`n[3/3] 설치 확인..." -ForegroundColor Yellow
& $VenvPy -c "import sys, cv2, pymcprotocol, fastapi; print(f'Python {sys.version.split()[0]} | OpenCV {cv2.__version__} | FastAPI {fastapi.__version__}')"
if ($LASTEXITCODE -ne 0) { throw "설치 확인 실패" }

Write-Host "`n[완료] run_station.bat 을 실행하면 http://127.0.0.1:8510 에서 V2 스테이션이 열립니다." -ForegroundColor Green
