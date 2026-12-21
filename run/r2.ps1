# R2 뚜껑 덮기 (.130) - r2.py 실행. run\r2.bat 더블클릭, 또는:
#   .\run\r2.ps1 -Mode run -Mag 8
#   .\run\r2.ps1 -Script r2_topplace.py      실제 티칭 좌표(Conty prj_topplace)로 .130 연동 (모드 1 = --plc)
#   .\run\r2.ps1 -Script <다른 파일>          (ROBOT\ 안의 다른 스크립트를 같은 점검 뒤에 실행)
# 12/16 기준 r2.py는 .130 래더에 없는 센서 번지(M114, M240~M243)를 기다린다 (PR #27). R2 담당 확인 전에는 실제 운전 금지.
param(
    [ValidateSet('', 'run', 'robot', 'dry')][string]$Mode = '',
    [double]$Speed = 0.3,
    [int]$Mag = -1,
    [string]$Script = 'r2.py',
    [switch]$NoPull,
    [switch]$NoHub,
    [switch]$NoWatch,            # 보는 화면(http://127.0.0.1:8782) 끄기
    [string]$Extra = ''          # 파이썬 스크립트에 그대로 넘길 인자, 예: -Extra "--cycles 1"
)
. "$PSScriptRoot\common.ps1"
$Rest = @(); if ($Extra.Trim()) { $Rest = @($Extra.Trim() -split '\s+') }
Initialize-Console 'R2 뚜껑 · .130'
$plc = '192.168.3.130'; $port = 5011; $robot = '192.168.3.6'
$robotDir = Join-Path $RepoRoot 'ROBOT'

Update-Repo $RepoRoot -NoPull:$NoPull -WantBranch 'main' -Ask:($Mode -ne 'dry')
if (-not (Test-Path (Join-Path $robotDir $Script))) { Write-Bad "ROBOT\$Script 없음"; Wait-Close; exit 1 }

$src = Get-Content (Join-Path $robotDir $Script) -Raw -Encoding UTF8
$hasHub = $src -match '"--hub"'
$hasWatch = $src -match '"--watch"'
$isR2 = $Script -eq 'r2.py'
$isTop = $Script -eq 'r2_topplace.py'

if (-not $Mode -and ($isR2 -or $isTop)) {
    Write-Step '모드'
    Write-Host '  1  실제 운전: .130 START(M421)를 기다려 뚜껑 덮기 (기본)'
    if ($isTop) { Write-Host '  2  로봇만 1번: PLC 없이 집기 -> 놓기' }
    else { Write-Host '  2  로봇만 1사이클: PLC 없이 (가짜 PLC)' }
    Write-Host '  3  장비 없이 순서 확인'
    $Mode = @{ '1' = 'run'; '2' = 'robot'; '3' = 'dry'; '' = 'run' }[(Read-Host '  번호').Trim()]
    if (-not $Mode) { $Mode = 'run' }
}
$mods = @('pymcprotocol', 'neuromeka')
if ($Mode -eq 'dry') { $mods = @() }
$py = Find-Python -Modules $mods -Extra @('E:\kjw\envs\indy312\Scripts\python.exe') -Pip 'neuromeka pymcprotocol'
if (-not $py) { Wait-Close; exit 1 }

if (-not (Stop-Duplicate 'r2\.py|r2_topplace\.py')) { Wait-Close; exit 1 }

Write-Step '장비'
if ($Mode -ne 'dry') { $null = Test-Device 'R2 로봇' $robot 20002 }
if ($Mode -eq 'run' -or -not ($isR2 -or $isTop)) { $null = Test-Device 'PLC .130 (R2 MC 포트)' $plc $port }

$a = @($Script)
if ($isR2) {
    $a += @('--speed', "$Speed")
    switch ($Mode) {
        'run'   { $a += @('--robot') }
        'robot' { $a += @('--robot', '--fake-plc') }
        'dry'   { $a += @('--fake-robot', '--fake-plc') }
    }
    if ($Mode -eq 'run') {
        if ($hasHub) { $hub = Get-HubUrl -NoHub:$NoHub; if ($hub) { $a += @('--hub', $hub) } }
        else { Write-Info '이 r2.py는 허브 보고가 없음 (PR #27 전). R2 기록은 .130 PLC 규칙으로만' }
        Write-Step '매거진'
        Write-Info '12/15 .130 래더는 D159(매거진 잔량)를 쓰지 않는다. 처음 한 번 넣어야 함'
        if ($Mag -lt 0 -and -not $Auto) {
            $m = Read-Host '매거진에 채운 뚜껑 수 (Enter = PLC 값 그대로)'
            if ($m -match '^\d+$') { $Mag = [int]$m }
        }
    }
    if ($Mode -ne 'dry' -and -not $NoWatch) { $a += @('--watch', '8782') }   # 읽기만. 로봇 동작은 같다
    if ($Mag -ge 0) { $first = $a + @('--mag', "$Mag") } else { $first = $a }
} elseif ($isTop) {
    $a += @('--speed', "$Speed")
    switch ($Mode) {
        'run'   { $a += @('--plc', $plc, '--port', "$port") }
        'robot' { }
        'dry'   { $a += @('--fake-robot', '--fake-plc') }
    }
    if ($Mode -eq 'run') {
        Write-Info '.130 래더: 오픈 설정 5011, 시험 우회 M505 · M507 OFF여야 START(M421)가 나온다'
        Write-Info '파지·자석 안착 센서 확인 없음: 동작을 끝내면 DONE (r2_topplace.py 머리말)'
    }
    if ($hasWatch -and -not $NoWatch) { $a += @('--watch', '8782') }
    $first = $a
} else {
    if ($hasWatch -and -not $NoWatch) { $a += @('--watch', '8782') }
    $first = $a
}
if ($Rest) { $first += $Rest; $a += @($Rest | Where-Object { $_ -notin @('--trays-empty', '--trays-full') }) }   # 다시 시작할 때 트레이 초기화 반복 금지

Write-Step '시작 전'
if ($isR2 -and $Mode -ne 'dry' -and $Auto -and $src -match '티칭 값 \(예시\)') {   # 예시 좌표로 실제 로봇을 움직이지 않는다
    Write-Bad 'R2 로봇: r2.py가 아직 예시 좌표라 켜지 않았습니다. R2 담당이 실제 좌표를 넣고 그 줄의 "(예시)"를 지우면 켜집니다.'
    Wait-Close; exit 0
}
if ($isR2 -and $Mode -ne 'dry') {
    Write-Warn 'r2.py 좌표는 예시 값 (실제 티칭은 r2_topplace.py에만). 센서 M114·M240~M243이 .130 래더에 없으면 에러 2로 멈춘다 (PR #27)'
    if (-not (Read-YesNo 'R2 담당과 확인했나요? 계속' $false)) { exit 0 }
}
Write-Info 'Conty 대기 상태, 비상정지 손 닿는 곳, 그리퍼 공압 ON'
if ($a -contains '--watch') { Open-Watch 8782 }
Invoke-Station $py $robotDir $first $a
