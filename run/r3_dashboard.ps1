# R3 대시보드 (그리퍼 R3, r3_dashboard.py). run\r3_dashboard.bat 더블클릭, 또는:
#   .\run\r3_dashboard.ps1                     메뉴에서 고르기
#   .\run\r3_dashboard.ps1 -Mode robot -Speed 0.2 -ZOffset 80
# 브라우저에서 http://127.0.0.1:8780 이 열린다. 수동(MANUAL)으로 시작 - 버튼을 누르기 전에는 움직이지 않는다.
param(
    [ValidateSet('', 'robot', 'line', 'sim')][string]$Mode = '',
    [double]$Speed = 0.3,
    [double]$ZOffset = -1,       # -1 = 물어보기 (robot 모드)
    [int]$HttpPort = 8780,
    [ValidateSet('', 'yes', 'no')][string]$Tablet = '',   # 와이파이 태블릿에서도 보기 (조작은 PIN)
    [string]$Pin = '',
    [switch]$NoHub,              # 허브(.92)로 기록을 보내지 않음
    [switch]$NoPull
)
. "$PSScriptRoot\common.ps1"
Initialize-Console 'R3 대시보드'
$plc = '192.168.3.110'; $port = 5012; $robot = '192.168.3.5'

Update-Repo $RepoRoot -NoPull:$NoPull

if (-not $Mode) {
    Write-Step '모드'
    Write-Host '  1  실제 R3 연결, PLC 없이 (수동 이동 · 조그 · 시험 작업)  (기본)'
    Write-Host '  2  실제 R3 + PLC .110 (신호 보기, 자동 = PLC START 대기)'
    Write-Host '  3  시뮬레이션 (로봇 · PLC 없이 PC에서 화면만)'
    $Mode = @{ '1' = 'robot'; '2' = 'line'; '3' = 'sim'; '' = 'robot' }[(Read-Host '  번호').Trim()]
    if (-not $Mode) { $Mode = 'robot' }
}

$mods = @('neuromeka', 'pymcprotocol', 'numpy')
if ($Mode -eq 'sim') { $mods = @('numpy') }
$py = Find-Python -Modules $mods -Extra @('E:\kjw\envs\indy312\Scripts\python.exe') -Pip 'neuromeka pymcprotocol numpy'
if (-not $py) { Read-Host 'Enter로 닫기'; exit 1 }
if (-not (Stop-Duplicate 'r3_dashboard\.py|r3_gripper\.py|r3\.py')) { Read-Host 'Enter로 닫기'; exit 1 }

Write-Step '장비'
if ($Mode -ne 'sim') {
    if (-not (Test-Device 'R3 로봇' $robot 20002)) { Write-Warn 'R3에 연결할 수 없음 - Conty 전원 · 랜선 확인'; Read-Host 'Enter로 닫기'; exit 1 }
}
if ($Mode -eq 'line' -and -not (Test-Device 'PLC .110 (R3 MC 포트)' $plc $port)) {
    Write-Warn 'PLC에 연결할 수 없음 - 1번(PLC 없이)으로 하거나 .110 오픈 설정(5012) 확인'; Read-Host 'Enter로 닫기'; exit 1
}

$a = @('r3_dashboard.py', '--speed', "$Speed", '--http-port', "$HttpPort")
switch ($Mode) {
    'robot' { $a += @('--robot', $robot, '--fake-plc') }
    'line'  { $a += @('--robot', $robot, '--plc', $plc, '--port', "$port") }
    'sim'   { $a += @('--fake-robot', '--fake-plc') }
}
if ($Mode -eq 'robot') {
    if ($ZOffset -lt 0) {
        $ZOffset = 0
        if (Read-YesNo '허공 운전? (HOME 말고 모든 목표를 80 mm 위로 - 처음 확인할 때 권장)' $true) { $ZOffset = 80 }
    }
    if ($ZOffset -gt 0) { $a += @('--z-offset', "$ZOffset") }
}

if ($Mode -eq 'line') {  # 운전(자동) 중 기록 + 작업 결과를 허브로 (logs\r3_station.jsonl에 먼저 쌓고 보냄, 허브가 꺼져도 R3는 그대로). 수동·티칭은 안 보냄
    $hub = Get-HubUrl -NoHub:$NoHub
    if ($hub) { $a += @('--hub', $hub) }
}

if (-not $Tablet) { $Tablet = if (Read-YesNo '태블릿(같은 와이파이)에서도 열기? 보기는 누구나, 조작은 PIN' $false) { 'yes' } else { 'no' } }
if ($Tablet -eq 'yes') {
    $a += '--lan'
    if ($Pin) { $a += @('--pin', $Pin) }
    $rule = Get-NetFirewallRule -DisplayName 'R3 dashboard' -ErrorAction SilentlyContinue
    if (-not $rule) {
        Write-Warn "방화벽에 $HttpPort 포트 허용이 없음 - 태블릿이 못 열 수 있음. 관리자 PowerShell에서 한 번:"
        Write-Host "    New-NetFirewallRule -DisplayName 'R3 dashboard' -Direction Inbound -Protocol TCP -LocalPort $HttpPort -RemoteAddress LocalSubnet -Action Allow -Profile Any"
    }
    Write-Info '태블릿 주소와 조작 PIN은 아래 대시보드 시작 줄에 나옴'
}

Write-Step '시작 전'
if ($Mode -ne 'sim') {
    Write-Info 'Conty 대기 상태, 비상정지 손 닿는 곳, 그리퍼 공압 ON'
    Write-Info '처음에는 [접근]만 눌러 위치 확인 -> 그다음 [파지]'
}
Write-Ok "브라우저: http://127.0.0.1:$HttpPort  (이 창을 닫으면 대시보드도 꺼짐)"

# 서버가 뜬 뒤 브라우저 열기
Start-Process (Join-Path $PSHOME 'powershell.exe') -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command', "Start-Sleep 3; Start-Process 'http://127.0.0.1:$HttpPort'"
Push-Location (Join-Path $RepoRoot 'ROBOT')
try { & $py @a } finally { Pop-Location }
if ($LASTEXITCODE) { Read-Host 'Enter로 닫기' }
