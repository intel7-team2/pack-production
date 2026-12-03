<#
.SYNOPSIS
    Battery Vision AI Web Station 실행 스크립트
#>
param(
    [int]$Port = 8500,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path $VenvPy) {
    $PyExe = $VenvPy
    Write-Host "[STATION] 가상환경(.venv) Python 사용: $PyExe" -ForegroundColor Green
} else {
    $PyExe = "python"
    Write-Host "[STATION] 경고: .venv가 없습니다. 전역 python으로 기동합니다." -ForegroundColor Yellow
    Write-Host "          YOLO 학습 / OpenCV 캘리브레이션을 위해 먼저 .\setup.ps1 을 실행하세요." -ForegroundColor Yellow
}

$Url = "http://127.0.0.1:$Port"
Write-Host "[STATION] 서버 주소: $Url (종료: Ctrl+C)" -ForegroundColor Cyan

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($TargetUrl)
        Start-Sleep -Seconds 2
        Start-Process $TargetUrl
    } -ArgumentList $Url | Out-Null
}

& $PyExe -m uvicorn station.app:app --host 127.0.0.1 --port $Port
