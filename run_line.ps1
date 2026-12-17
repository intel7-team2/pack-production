# 라인 운전용 시작 스크립트 (V2 비전 (.130)). run_line.bat 더블클릭.
# 하는 일: git pull -> .venv 확인 -> PLC ping -> 허브 주소·토큰·시계 확인 -> V2 스테이션 실행
# 점검은 알려 주기만 한다. 허브가 없어도 스테이션과 라인은 그대로 돈다 (라인 독립 원칙).
#   .\run_line.ps1 -NoPull     git을 건드리지 않음
#   .\run_line.ps1 -NoHub      허브 없이
# 원본: pack-production main의 run/ (로봇·허브용과 같은 점검). Windows PowerShell 5.1에서 돈다.
param([switch]$NoPull, [switch]$NoHub)

$Station   = 'V2 비전 (.130)'
$Branch    = 'vision-v2'
$Devices   = [ordered]@{ 'PLC .130' = '192.168.3.130' }          # 이름 = IP (ping만. MC 포트는 스테이션이 붙는다)
$UsesHub   = $true
$Setup     = 'setup.ps1'
$Notes     = @(
    '.130 5020은 비전2용 (허브는 5021)',
    '화면의 Hub URL 칸은 PACK_HUB_URL로 채워짐. 비우면 PLC만 연결',
    '시험 우회 .130 M505 · M507 · M508은 실운전 때 OFF'
)
$DefaultHub = 'http://192.168.3.92:8771'   # 브리지 PC (라인 PC .92, 12/16)

$Root = $PSScriptRoot
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
try { $Host.UI.RawUI.WindowTitle = "$Station 스테이션" } catch {}
function Ok([string]$m)   { Write-Host "  [ok]   $m" -ForegroundColor Green }
function Warn([string]$m) { Write-Host "  [주의] $m" -ForegroundColor Yellow }
function Bad([string]$m)  { Write-Host "  [없음] $m" -ForegroundColor Red }
function Info([string]$m) { Write-Host "         $m" -ForegroundColor DarkGray }
function Step([string]$m) { Write-Host ''; Write-Host "-- $m" -ForegroundColor Cyan }

Write-Host ''
Write-Host "== $Station 스테이션 ==  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  PC $env:COMPUTERNAME" -ForegroundColor Cyan

Step '저장소'
Push-Location $Root
$branch = (git rev-parse --abbrev-ref HEAD 2>$null)
if (-not $branch) { Warn 'git 저장소가 아님 (pull 건너뜀)' }
else {
    if ($branch -ne $Branch) { Warn "지금 브랜치 '$branch' (라인 운전은 '$Branch'). 바꾸려면: git switch $Branch" }
    # 이 PC에서 고친 파일(config.json 등)이 있으면 pull하지 않는다 (--autostash 충돌 표시가 파일에 남는 것을 막음)
    $dirty = git status --porcelain --untracked-files=no
    if ($NoPull) { Info 'pull 건너뜀 (-NoPull)' }
    elseif ($dirty) {
        Warn '이 PC에서 고친 파일이 있어 pull 건너뜀 (지금 코드로 진행):'
        $dirty | Select-Object -First 6 | ForEach-Object { Info "$_" }
        Info '최신으로 받으려면: 고친 것을 커밋하거나 git stash, 그다음 다시 실행'
    } else {
        $out = git pull --ff-only 2>&1
        if ($LASTEXITCODE -eq 0) { Ok "git pull ($branch): $(($out | Select-Object -Last 1))" }
        else { Warn 'git pull 실패, 지금 코드로 진행:'; $out | Select-Object -Last 4 | ForEach-Object { Info "$_" } }
    }
    Info "커밋 $(git log -1 --format='%h %ad %s' --date=format:'%m/%d %H:%M')"
}
Pop-Location

Step '파이썬'
$venv = Join-Path $Root '.venv\Scripts\python.exe'
if (Test-Path $venv) { Ok "$venv ($(& $venv -c 'import sys; print(sys.version.split()[0])' 2>$null))" }
else { Bad ".venv 없음. 먼저 $Setup 실행 (없으면 전역 python으로 실행)" }

Step '장비 (ping)'
foreach ($k in $Devices.Keys) {
    $ok = $false
    try { $ok = ((New-Object Net.NetworkInformation.Ping).Send($Devices[$k], 800).Status -eq 'Success') } catch {}
    if ($ok) { Ok "$k $($Devices[$k])" } else { Bad "$k $($Devices[$k]) ping 안 됨 (전원·랜선·IP 확인)" }
}
$cfgPath = Join-Path $Root 'configs\config.json'
if (Test-Path $cfgPath) {
    try { $c = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json; Info "configs\config.json: PLC $($c.plc.ip):$($c.plc.port)" } catch {}
}

if ($UsesHub) {
    Step '허브 (기록 전송, 없어도 라인은 돈다)'
    if ($NoHub) { Remove-Item env:PACK_HUB_URL -ErrorAction SilentlyContinue; Info '허브 없이 (-NoHub)' }
    else {
        if (-not $env:PACK_HUB_URL) { $env:PACK_HUB_URL = [Environment]::GetEnvironmentVariable('PACK_HUB_URL', 'User') }
        if (-not $env:PACK_HUB_URL) { $env:PACK_HUB_URL = $DefaultHub }
        if (-not $env:PACK_HUB_TOKEN) { $env:PACK_HUB_TOKEN = [Environment]::GetEnvironmentVariable('PACK_HUB_TOKEN', 'User') }
        if (-not $env:PACK_HUB_TOKEN -and -not [Console]::IsInputRedirected) {
            Warn 'PACK_HUB_TOKEN이 이 PC에 없음 (허브 PC의 값과 같아야 함)'
            $s = Read-Host '토큰 붙여넣기 (Enter = 이번엔 허브 없이)' -AsSecureString
            $t = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
            if ($t) { $env:PACK_HUB_TOKEN = $t; [Environment]::SetEnvironmentVariable('PACK_HUB_TOKEN', $t, 'User'); Ok '토큰 저장 (다음부터 묻지 않음)' }
        }
        if (-not $env:PACK_HUB_TOKEN) { Remove-Item env:PACK_HUB_URL -ErrorAction SilentlyContinue; Info '토큰 없음: 허브 없이 진행' }
        else {
            # 허브에 HTTP로 묻고 Date 헤더로 시계 차이 확인 (아카데미 망은 NTP가 막혀 있다)
            $resp = $null
            try {
                $req = [Net.WebRequest]::Create("$($env:PACK_HUB_URL.TrimEnd('/'))/stations"); $req.Timeout = 2000; $req.KeepAlive = $false
                $req.Headers.Add('Authorization', "Bearer $env:PACK_HUB_TOKEN"); $resp = $req.GetResponse()
            } catch [Net.WebException] { $resp = $_.Exception.Response } catch {}
            if ($resp) {
                Ok "허브 $env:PACK_HUB_URL (화면에서 시작하면 --hub로 붙는다)"
                try {
                    $d = $resp.Headers['Date']; $resp.Close()
                    $off = ((Get-Date).ToUniversalTime() - [DateTime]::Parse($d).ToUniversalTime()).TotalSeconds
                    if ([Math]::Abs($off) -gt 3) { Warn "이 PC 시계가 허브보다 약 $([Math]::Round($off, 0)) 초 다름. Windows 시간 설정에서 맞추기" }
                    else { Ok "시계 차이 약 $([Math]::Round($off, 0)) 초" }
                } catch {}
            } else { Warn "허브 $env:PACK_HUB_URL 응답 없음. 켜지면 밀린 기록을 보낸다" }
        }
    }
}

if ($Notes.Count) { Step '시작 전'; foreach ($n in $Notes) { Info $n } }

Step '스테이션 시작 (127.0.0.1:8510)'
Push-Location $Root
try {
    $listening = @(Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8510 -State Listen -ErrorAction SilentlyContinue)
    if ($listening.Count -gt 0) {
        $pids = ($listening | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
        Bad "포트 8510이 이미 사용 중입니다 (PID: $pids). 기존 창을 닫고 다시 실행하세요."
        Info "강제 종료: taskkill /PID $($listening[0].OwningProcess) /F"
        exit 1
    }
    $pyExe = if (Test-Path $venv) { $venv } else { 'python' }
    Info "Python: $pyExe"
    Info 'URL: http://127.0.0.1:8510 (중지: Ctrl+C)'
    Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'timeout /t 2 /nobreak >nul && start http://127.0.0.1:8510' -WindowStyle Hidden
    & $pyExe -m uvicorn station.app:app --host 127.0.0.1 --port 8510 --no-access-log
} finally {
    Pop-Location
}
