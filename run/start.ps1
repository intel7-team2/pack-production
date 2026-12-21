# PC 하나의 스테이션을 한 번에: 비전·전압을 먼저 켜고, 로봇 프로그램을 이 창에서 실행한다.
# 저장소 맨 위의 START_*.bat이 부른다 (더블클릭, 글자 입력 없음. 꼭 물어볼 것만 예/아니오 창).
#   .\run\start.ps1 -Stations V2,R2 -Mode dry   장비 없이
# 프로그램은 따로 돈다 (비전은 자기 창). 비전이 죽어도 로봇이 멈추지 않고, 로봇을 다시 시작해도 비전은 그대로다.
param(
    [Parameter(Mandatory = $true)][string[]]$Stations,
    [ValidateSet('run', 'robot', 'dry')][string]$Mode = 'run',
    [double]$Speed = 0,            # 0 = 로봇 스크립트의 기본값 (R1 0.4, R2·R3 0.3)
    [switch]$Auto,               # 창으로만 묻기 (START_*.bat)
    [switch]$NoPull,
    [switch]$NoHub,
    [int]$TurnSpeed = 0,         # R1: 높은 곳 가로 이동 상한 % (0 = 기본 40)
    [int]$TurnAcc = 0,           # R1: 그 이동의 가속도 % (0 = 기본 46)
    [switch]$Blend,              # R1: 위로 -> 가로를 멈추지 않고 이어서
    [switch]$Console,            # R1: PC 관제 화면 http://127.0.0.1:8785 (START_R1_CONSOLE.bat)
    [int]$WaitSec = 60           # 비전·전압 화면이 뜰 때까지 기다리는 시간
)
if ($Auto) { $env:PACK_AUTO = '1' }
. "$PSScriptRoot\common.ps1"
Initialize-Console "팩 라인 · $($Stations -join ' + ')"

# Order = 켜는 순서 (로봇은 맨 뒤). Port = 켜졌는지 확인할 화면, Bridge = PLC 연결 시작까지 해야 하는 비전
$All = [ordered]@{
    HUB = @{ Name = '허브'; File = 'hub.ps1'; Port = 8770 }
    V1  = @{ Name = '비전1 (.140)'; Branch = 'vision-ai'; Port = 8500; Bridge = $true; Watch = 8783 }
    V2  = @{ Name = '비전2 (.130)'; Branch = 'vision-v2'; Port = 8510; Bridge = $true; Watch = 8784 }
    VT  = @{ Name = '전압 (.120)'; Branch = 'voltage-station'; Port = 8600 }
    R1  = @{ Name = 'R1 로봇 (.150, QR 카메라 포함)'; File = 'r1.ps1'; Robot = $true }
    R2  = @{ Name = 'R2 로봇 (.130)'; File = 'r2.ps1'; Robot = $true }
    R3  = @{ Name = 'R3 로봇 (.110)'; File = 'r3_dashboard.ps1'; Robot = $true }
}
function Split-Stations([string[]]$s) {
    $want = @(($s -join ' ').ToUpper() -split '[\s,+]+' | Where-Object { $_ })
    $bad = @($want | Where-Object { -not $All.Contains($_) })
    if ($bad.Count) { Write-Warn "모르는 이름: $($bad -join ', ')  (쓸 수 있는 것: $($All.Keys -join ' '))" }
    return @($All.Keys | Where-Object { $want -contains $_ })
}

$list = @(Split-Stations $Stations)
if (-not $list.Count) { Write-Bad '켤 스테이션이 없음'; Wait-Close; exit 1 }
$robots = @($list | Where-Object { $All[$_].Robot })
if ($robots.Count -gt 1) { Write-Bad "로봇은 한 창에 하나만: $($robots -join ', ')"; Wait-Close; exit 1 }
Write-Ok "이 PC: $($list -join ' + ')"

# 허브 주소·토큰을 여기서 한 번만 묻고 새 창들이 물려받는다
if ($Mode -eq 'run' -and -not $NoHub -and ($list | Where-Object { $_ -ne 'HUB' -and $_ -ne 'VT' })) {
    $u = Get-HubUrl
    if ($u) { $env:PACK_HUB_URL = $u } else { $NoHub = $true }
}

# ---------------------------------------------------------------- 비전 · 전압 · 허브
# 비전·전압은 브랜치가 다른 폴더에 있다: $env:PACK_V2_DIR 같은 지정 > 이 저장소 옆 폴더 > 바탕화면·문서·드라이브
function Find-Station([string]$Key, [string]$Branch) {
    $d = [Environment]::GetEnvironmentVariable("PACK_${Key}_DIR")
    $roots = @((Split-Path -Parent $RepoRoot), [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('MyDocuments'), $HOME, 'C:\', 'D:\', 'E:\', 'E:\kjw')
    $dirs = @(); if ($d) { $dirs += $d }
    foreach ($r in $roots) {
        if ($r -and (Test-Path $r)) { $dirs += @(Get-ChildItem $r -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }) }
    }
    foreach ($x in $dirs) {
        $f = Join-Path $x 'run_line.ps1'
        if ((Test-Path $f) -and (Select-String -Path $f -Pattern "^\`$Branch\s*=\s*'$Branch'" -Quiet)) { return $x }
    }
    return $null
}
function Test-Listen([int]$Port) { return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) }
function Start-Window([string]$File, [string]$Dir, [string[]]$Argv) {
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $w = @{}; if ($Auto) { $w.WindowStyle = 'Minimized' }
    Start-Process $ps @w -WorkingDirectory $Dir -ArgumentList (@('-NoProfile', '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$File`"") + $Argv)
}
function Invoke-Api([string]$Url, $Body = $null) {
    if ($null -eq $Body) { return Invoke-RestMethod $Url -TimeoutSec 5 }
    return Invoke-RestMethod $Url -Method Post -TimeoutSec 30 -ContentType 'application/json' -Body ($Body | ConvertTo-Json)
}

# 처음 한 번: 브랜치 받기 + 그 폴더의 setup (파이썬 패키지). 없는 것만 한다
function Install-Station([string]$Name, [string]$Branch, [string]$Dir) {
    $new = -not $Dir
    if ($new) { $Dir = Join-Path (Split-Path -Parent $RepoRoot) "pack-production-$Branch" }
    if (-not (Read-YesNo "$Name 프로그램이 이 PC에 설치되지 않았습니다.`n지금 설치할까요? (처음 한 번, 인터넷 필요, 몇 분)" $true)) { return $null }
    if ($new) {
        git clone -b $Branch --single-branch https://github.com/intel7-team2/pack-production.git $Dir
        if ($LASTEXITCODE -ne 0) { Write-Bad "$Name 받기 실패 (인터넷 확인)"; return $null }
    }
    Push-Location $Dir
    try {
        if (Test-Path 'setup.ps1') { & (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') -NoProfile -ExecutionPolicy Bypass -File 'setup.ps1' | Out-Host }
        else { & cmd /c 'setup.bat --nopause' | Out-Host }
    } finally { Pop-Location }
    if (Test-Path (Join-Path $Dir '.venv\Scripts\python.exe')) { Write-Ok "$Name 설치 끝"; return $Dir }
    Write-Bad "$Name 설치 실패. 위 글 확인"; return $null
}

# 비전 화면의 [시작] 버튼과 같은 요청. 이게 켜져야 PLC 트리거를 받는다
# 되면 $true
function Start-Bridge([string]$Name, [int]$Port) {
    $api = "http://127.0.0.1:$Port/api/bridge"; $mock = $Mode -eq 'dry'
    try {
        $st = Invoke-Api "$api/status"
        if ($st.running) {
            if (("$($st.command)" -match '--mock') -eq $mock) { Write-Ok "$Name PLC 연결은 이미 켜져 있음"; return $true }
            Write-Warn "$Name 이(가) 다른 모드로 돌고 있음: $($st.command)"
            if (-not (Read-YesNo '끄고 이 모드로 다시 시작할까요?' $true)) { return $false }
            $null = Invoke-Api "$api/stop" @{}; Start-Sleep 1
        }
        $body = @{ mock_cam = $mock; mock_plc = $mock; preview = $false; hub_url = '' }
        if (-not $mock -and -not $NoHub -and $env:PACK_HUB_URL) { $body.hub_url = $env:PACK_HUB_URL }
        $null = Invoke-Api "$api/start" $body
        Start-Sleep 4                                        # 카메라·PLC가 없으면 이 안에 죽는다
        $st = Invoke-Api "$api/status"
        if ($st.running) { Write-Ok "$Name 판정 시작 (화면의 [시작]과 같음)"; $bad = @($st.logs | Where-Object { $_ -match '실패|오류|[Ee]rror' }) | Select-Object -Last 2 }
        else { Write-Bad "$Name 판정 프로그램이 바로 꺼짐. 화면에서 확인"; $bad = @($st.logs) | Select-Object -Last 4 }
        foreach ($l in $bad) { Write-Info "$l" }
        return [bool]$st.running
    } catch {
        $why = $_.Exception.Message; if ($_.ErrorDetails.Message) { $why = $_.ErrorDetails.Message }
        Write-Bad "$Name 판정을 시작하지 못함. 화면에서 [시작]: http://127.0.0.1:$Port"; Write-Info $why
        return $false
    }
}

# 비전 보는 화면 (읽기만 하는 별도 프로그램. 꺼져도 판정·라인은 그대로)
function Start-VisionWatch([string]$Key, [int]$Port) {
    if (-not (Test-Listen $Port)) {
        $py = Find-Python -Modules @('json')
        if (-not $py) { return }
        Start-Process $py -WindowStyle Minimized -WorkingDirectory (Join-Path $RepoRoot 'ROBOT') -ArgumentList 'vision_watch.py', $Key
    }
    Open-Watch $Port
}

$side = @($list | Where-Object { -not $All[$_].Robot })
if ($Mode -eq 'robot') { $side = @() }
$up = @()
foreach ($k in $side) {
    $s = $All[$k]; Write-Step $s.Name
    if (Test-Listen $s.Port) { Write-Ok "이미 켜져 있음 (포트 $($s.Port))"; $up += $k; continue }
    $argv = @(); if ($NoPull) { $argv += '-NoPull' }
    if ($s.File) {
        if ($Mode -eq 'dry') { $argv += '-Fake' }
        Start-Window (Join-Path $PSScriptRoot $s.File) $RepoRoot $argv
    } else {
        $dir = Find-Station $k $s.Branch
        if (-not $dir -or -not (Test-Path (Join-Path $dir '.venv\Scripts\python.exe'))) { $dir = Install-Station $s.Name $s.Branch $dir }
        if (-not $dir) { Write-Bad "$($s.Name) 프로그램이 없음"; continue }
        Write-Info $dir
        if ($NoHub -or $Mode -eq 'dry') { $argv += '-NoHub' }
        Start-Window (Join-Path $dir 'run_line.ps1') $dir $argv
    }
    $up += $k
}
$ready = @()
foreach ($k in $up) {
    $s = $All[$k]; $t = (Get-Date).AddSeconds($WaitSec)
    while (-not (Test-Listen $s.Port) -and (Get-Date) -lt $t) { Start-Sleep -Milliseconds 500 }
    if (-not (Test-Listen $s.Port)) { Write-Bad "$($s.Name) 화면이 ${WaitSec}초 안에 안 뜸. 그 창의 글 확인"; continue }
    Write-Ok "$($s.Name) http://127.0.0.1:$($s.Port)"; $ready += $k
    if ($s.Bridge -and -not (Start-Bridge $s.Name $s.Port)) { $ready = @($ready | Where-Object { $_ -ne $k }) }
    if ($s.Watch -and -not ($Console -and $k -eq 'V1')) { Start-VisionWatch $k $s.Watch }   # 관제 화면에 V1 판정이 있다
    if ($k -eq 'HUB' -and $Auto) { Start-Process "http://127.0.0.1:$($s.Port)" }
}

# ---------------------------------------------------------------- 로봇 (이 창)
$missing = @($side | Where-Object { $ready -notcontains $_ })
if ($missing.Count) { Write-Step '확인'; Write-Warn "안 켜진 것: $(@($missing | ForEach-Object { $All[$_].Name }) -join ', ')" }
if (-not $robots.Count) { if ($missing.Count -and $Auto) { Wait-Close }; exit 0 }
if ($missing.Count -and $Mode -eq 'run' -and -not (Read-YesNo ((@($Trouble | Select-Object -Last 2) + @('', '그래도 로봇을 시작할까요?')) -join "`n") $false)) { exit 0 }

$r = $robots[0]; $p = @{ Mode = $Mode; NoPull = $NoPull; NoHub = $NoHub }
if ($Speed -gt 0) { $p.Speed = $Speed }
if ($r -eq 'R3') { $p.Tablet = 'no'; $p.Mode = @{ run = 'line'; robot = 'robot'; dry = 'sim' }[$Mode] }
elseif ($Mode -eq 'dry') {
    $p.Speed = 1
    $p.Extra = @{ R1 = '--watch 8781 --trays-full --cycles 99'; R2 = '--watch 8782 --cycles 0' }[$r]
}
if ($Console -and $r -eq 'R1') { $p.Console = $true }
if ($r -eq 'R1') { if ($TurnSpeed -gt 0) { $p.TurnSpeed = $TurnSpeed }; if ($TurnAcc -gt 0) { $p.TurnAcc = $TurnAcc }; if ($Blend) { $p.Blend = $true } }
& (Join-Path $PSScriptRoot $All[$r].File) @p
