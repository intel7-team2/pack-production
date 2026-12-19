# R3 OK/NG 분류 (.110) - r3.py 실행. run\r3.bat 더블클릭, 또는:
#   .\run\r3.ps1                       메뉴에서 고르기
#   .\run\r3.ps1 -Mode robot -Speed 0.2  PLC 없이 로봇 1사이클 (티칭 확인)
#   .\run\r3.ps1 -Mode run -Extra "--z-offset 100"   (r3.py에 그대로 넘김)
param(
    [ValidateSet('', 'run', 'robot', 'dry')][string]$Mode = '',
    [double]$Speed = 0.3,
    [ValidateSet('OK', 'NG')][string]$FakeJudge = 'OK',
    [switch]$NoPull,
    [switch]$NoHub,
    [string]$Extra = ''          # 파이썬 스크립트에 그대로 넘길 인자, 예: -Extra "--cycles 1"
)
. "$PSScriptRoot\common.ps1"
$Rest = @(); if ($Extra.Trim()) { $Rest = @($Extra.Trim() -split '\s+') }
Initialize-Console 'R3 분류 · .110'
$plc = '192.168.3.110'; $port = 5012; $robot = '192.168.3.5'

Update-Repo $RepoRoot -NoPull:$NoPull -WantBranch 'main' -Ask:($Mode -ne 'dry')

if (-not $Mode) {
    Write-Step '모드'
    Write-Host '  1  실제 운전: .110 START(M441)를 기다려 판정(D312)대로 OK/NG 트레이에 (기본)'
    Write-Host '  2  로봇만 1사이클: PLC 없이 (가짜 판정), 티칭 좌표 확인'
    Write-Host '  3  장비 없이 순서 확인 (가짜 PLC·로봇)'
    $Mode = @{ '1' = 'run'; '2' = 'robot'; '3' = 'dry'; '' = 'run' }[(Read-Host '  번호').Trim()]
    if (-not $Mode) { $Mode = 'run' }
}
$mods = @('pymcprotocol', 'neuromeka')
if ($Mode -eq 'dry') { $mods = @() }
$py = Find-Python -Modules $mods -Extra @('E:\kjw\envs\indy312\Scripts\python.exe') -Pip 'neuromeka pymcprotocol'
if (-not $py) { Wait-Close; exit 1 }

if (-not (Stop-Duplicate 'r3\.py')) { Wait-Close; exit 1 }

Write-Step '장비'
if ($Mode -ne 'dry') { $null = Test-Device 'R3 로봇' $robot 20002 }
if ($Mode -eq 'run') {
    if (-not (Test-Device 'PLC .110 (R3 MC 포트)' $plc $port)) {
        Write-Info '로봇 없이도 라인은 돈다: READY(M440)가 없으면 .110 스토퍼가 5초 뒤 내려감'
    }
}

$a = @('r3.py', '--speed', "$Speed")
switch ($Mode) {
    'run'   { $a += @('--robot') }
    'robot' { $a += @('--robot', '--fake-plc', '--fake-judge', $FakeJudge) }
    'dry'   { $a += @('--fake-robot', '--fake-plc', '--fake-judge', $FakeJudge) }
}
if ($Mode -eq 'run') {
    $hub = Get-HubUrl -NoHub:$NoHub
    if ($hub) { $a += @('--hub', $hub) }
}
if ($Mode -eq 'robot' -and -not ($Rest -contains '--z-offset')) {
    if (Read-YesNo '허공 운전? (대기 위치 말고 모두 100 mm 위로, 하우징 없이 경로만 확인)' $true) { $a += @('--z-offset', '100') }
}

Write-Step '트레이'
Write-Info '적재 수량 복구 순서: PLC D160/D161 -> ROBOT\logs\r3_tray_state.json. 둘 다 없으면 놓지 않고 멈춤'
Write-Info 'r3_dashboard.py를 쓴 뒤라면 D160/D161은 GOOD/FINAL-NG 박스 수량이라 맞지 않는다: 트레이를 비우고 y'
$first = $a
if ($Mode -eq 'dry' -or (Read-YesNo 'OK·NG 트레이를 지금 비웠나요? (첫 실행이면 비우고 y)' $false)) { $first = $a + '--trays-empty' }
if ($Rest) { $first += $Rest; $a += @($Rest | Where-Object { $_ -notin @('--trays-empty', '--trays-full') }) }   # 다시 시작할 때 트레이 초기화 반복 금지

Write-Step '시작 전'
Write-Warn 'r3.py 티칭 값(집기 · OK 1번 칸 · NG 1번 칸)이 실제 좌표인지 확인. 예시 값이면 2번(로봇만)부터'
Write-Info 'Conty 대기 상태, 비상정지 손 닿는 곳, 흡착 공압 ON'
if ($Mode -eq 'run') { Write-Info '.110 RUN, 판정이 있는 팩만 START. 로봇 ERROR면 스토퍼 유지 (HMI 03에서 확인)' }
Invoke-Station $py (Join-Path $RepoRoot 'ROBOT') $first $a
