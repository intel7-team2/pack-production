# R1 셀 삽입 (.150) - r1_qr_plc.py 실행. run\r1.bat 더블클릭, 또는:
#   .\run\r1.ps1                    메뉴에서 고르기
#   .\run\r1.ps1 -Mode run -Speed 0.2
#   .\run\r1.ps1 -Mode run -Extra "--cycles 1"   (r1_qr_plc.py에 그대로 넘김)
param(
    [ValidateSet('', 'run', 'robot', 'dry')][string]$Mode = '',
    [double]$Speed = 0.4,          # 12/20: 0.3 -> 0.4 (r1_qr_plc.py 기본값과 같게)
    [switch]$NoPull,
    [switch]$NoHub,
    [switch]$NoWatch,            # 보는 화면(http://127.0.0.1:8781) 끄기
    [switch]$Console,            # r1_qr_plc.py 대신 R1 관제 프로그램(r1_console.py): 같은 운전 + 화면 http://127.0.0.1:8785
                                 #   (QR 카메라 실시간, V1 판정, 자동 운전은 화면의 [자동 운전 시작]으로)
    [int]$TurnSpeed = 0,         # 높은 곳 가로 이동 상한 % (0 = r1_qr.py 기본 40, 충돌 감도 3 동안). 알람 나면 낮춘다
    [int]$TurnAcc = 0,           # 그 이동의 가속도 % (0 = 기본 46). J1 알람이 나면 이것부터 낮춘다 (전: 15)
    [switch]$Blend,              # 위로 -> 가로를 멈추지 않고 이어서 (12/21 실물 미확인)
    [string]$Extra = ''          # 파이썬 스크립트에 그대로 넘길 인자, 예: -Extra "--cycles 1"
)
. "$PSScriptRoot\common.ps1"
$Rest = @(); if ($Extra.Trim()) { $Rest = @($Extra.Trim() -split '\s+') }
Initialize-Console 'R1 셀 삽입 · .150'
$plc = '192.168.3.150'; $port = 5010; $robot = '192.168.3.7'

Update-Repo $RepoRoot -NoPull:$NoPull -WantBranch 'main' -Ask:($Mode -ne 'dry')

if (-not $Mode) {
    Write-Step '모드'
    Write-Host '  1  실제 운전: .150 START(M401)를 기다려 셀 4개 삽입 (기본)'
    Write-Host '  2  로봇만 1벌: PLC 없이 (가짜 PLC), 티칭·QR 확인'
    Write-Host '  3  장비 없이 순서 확인 (가짜 PLC·로봇·QR)'
    $Mode = @{ '1' = 'run'; '2' = 'robot'; '3' = 'dry'; '' = 'run' }[(Read-Host '  번호').Trim()]
    if (-not $Mode) { $Mode = 'run' }
}
$mods = @('pymcprotocol', 'neuromeka', 'cv2', 'zxingcpp', 'numpy')
if ($Mode -eq 'dry') { $mods = @() }
$py = Find-Python -Modules $mods -Extra @('E:\kjw\envs\indy312\Scripts\python.exe') -Pip 'neuromeka pymcprotocol opencv-python zxing-cpp numpy'
if (-not $py) { Wait-Close; exit 1 }

if (-not (Stop-Duplicate 'r1_qr_plc\.py|r1\.py|r1_qr\.py|r1_console\.py')) { Wait-Close; exit 1 }

Write-Step '장비'
if ($Mode -ne 'dry') { $null = Test-Device 'R1 로봇' $robot 20002 }
if ($Mode -eq 'run') { $null = Test-Device 'PLC .150 (R1 MC 포트)' $plc $port }

$a = @($(if ($Console) { 'r1_console.py' } else { 'r1_qr_plc.py' }), '--speed', "$Speed")
if ($TurnSpeed -gt 0) { $a += @('--turn-speed', "$TurnSpeed") }
if ($TurnAcc -gt 0) { $a += @('--turn-acc', "$TurnAcc") }
if ($Blend) { $a += @('--blend') }
switch ($Mode) {
    'run'   { $a += @('--robot') }
    'robot' { $a += @('--robot', '--fake-plc', '--cycles', '1') }
    'dry'   { $a += @('--fake-robot', '--fake-plc', '--fake-qr', '--cycles', '1') }
}
if ($Mode -ne 'dry') {
    $hub = Get-HubUrl -NoHub:$NoHub
    if ($hub) { $a += @('--hub', $hub) }
}

if ($Mode -ne 'dry' -and -not $NoWatch) { $a += @('--watch', '8781') }   # 읽기만. 로봇 동작은 같다

Write-Step '트레이'
Write-Info '저장된 남은 칸: ROBOT\logs\r1_qr_plc_tray.json'
$first = $a
if ($Mode -ne 'dry' -and (Read-YesNo "노랑(+)·파랑(-) 트레이를 방금 16칸 다 채웠나요?`n(아니오 = 지난번에 이어서)" $false)) { $first = $a + '--trays-full' }
if ($Rest) {
    $first += $Rest
    # 다시 시작할 때 트레이 초기화·시작 칸·빈 하우징 반복 금지 (셀이 든 하우징에 또 놓거나 빈 칸으로 간다)
    $skip = $false
    foreach ($x in $Rest) {
        if ($skip) { $skip = $false; continue }
        if ($x -in @('--yellow-start', '--blue-start')) { $skip = $true; continue }
        if ($x -in @('--trays-empty', '--trays-full', '--new-housing') -or $x -match '^--(yellow|blue)-start=') { continue }
        $a += $x
    }
}

Write-Step '시작 전'
Write-Info 'Conty 대기 상태, 비상정지 손 닿는 곳, 그리퍼 공압 ON'
if ($Mode -eq 'run') { Write-Info '.150 RUN, M101(운전 중) ON. 기본 속도 0.4. 처음 보는 동작은 -Speed 0.2~0.3' }
if ($Console) { Open-Watch 8785; Write-Info '로봇은 화면의 [자동 운전 시작]을 누를 때 움직인다' }   # 8781은 열지 않는다 (서버는 켜 둠, HMI용)
elseif ($a -contains '--watch' -or $Rest -contains '--watch') { Open-Watch 8781 }
Invoke-Station $py (Join-Path $RepoRoot 'ROBOT') $first $a
