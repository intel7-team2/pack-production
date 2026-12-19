# 이 PC의 스테이션을 한 번에: 비전·전압을 먼저 켜고, 로봇 프로그램을 이 창에서 실행한다. run\start.bat 더블클릭.
#   처음 한 번 이 PC에 있는 스테이션을 고르면 기억한다 (사용자 환경 변수 PACK_STATIONS)
#   .\run\start.ps1 -Pick                      다시 고르기
#   .\run\start.ps1 -Stations V2,R2 -Mode dry  이번만 이렇게
# 프로그램은 따로 돈다 (비전은 자기 창). 비전이 죽어도 로봇이 멈추지 않고, 로봇을 다시 시작해도 비전은 그대로다.
param(
    [string[]]$Stations = @(),
    [ValidateSet('', 'run', 'robot', 'dry')][string]$Mode = '',
    [double]$Speed = 0.3,
    [switch]$Pick,
    [switch]$NoPull,
    [switch]$NoHub,
    [int]$WaitSec = 60           # 비전·전압 화면이 뜰 때까지 기다리는 시간
)
. "$PSScriptRoot\common.ps1"
Initialize-Console '팩 라인 시작'

# Order = 켜는 순서 (로봇은 맨 뒤). Port = 켜졌는지 확인할 화면, Bridge = PLC 연결 시작까지 해야 하는 비전
$All = [ordered]@{
    HUB = @{ Name = '허브'; File = 'hub.ps1'; Port = 8770 }
    V1  = @{ Name = '비전1 (.140)'; Branch = 'vision-ai'; Port = 8500; Bridge = $true }
    V2  = @{ Name = '비전2 (.130)'; Branch = 'vision-v2'; Port = 8510; Bridge = $true }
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

# ---------------------------------------------------------------- 어느 스테이션
$list = @(Split-Stations $Stations)
if (-not $list.Count -and -not $Pick) { $list = @(Split-Stations @("$([Environment]::GetEnvironmentVariable('PACK_STATIONS', 'User'))")) }
if (-not $list.Count) {
    if ([Console]::IsInputRedirected) { Write-Bad '-Stations 가 필요함 (예: -Stations V2,R2)'; exit 1 }
    Write-Step '이 PC에 있는 스테이션'
    foreach ($k in $All.Keys) { Write-Host ("  {0,-4} {1}" -f $k, $All[$k].Name) }
    $list = @(Split-Stations @(Read-Host '  이 PC 것을 모두 (예: V2 R2)'))
    if (-not $list.Count) { Write-Bad '고른 것이 없음'; exit 1 }
    [Environment]::SetEnvironmentVariable('PACK_STATIONS', ($list -join ' '), 'User')
    Write-Ok "기억함: $($list -join ' ')  (바꾸기: run\start.bat -Pick)"
}
$robots = @($list | Where-Object { $All[$_].Robot })
if ($robots.Count -gt 1) { Write-Bad "로봇은 한 창에 하나만: $($robots -join ', ')"; exit 1 }
Write-Ok "이 PC: $($list -join ' + ')"

if (-not $Mode) {
    if ([Console]::IsInputRedirected) { Write-Bad '-Mode 가 필요함 (run · robot · dry)'; exit 1 }
    Write-Step '모드'
    Write-Host '  1  실제 운전: 비전은 카메라·PLC 연결까지 시작, 로봇은 PLC START 대기 (기본)'
    if ($robots.Count) { Write-Host '  2  로봇만: 비전·PLC 없이 실제 로봇' }
    Write-Host '  3  장비 없이: 비전은 샘플 사진, 로봇은 시뮬레이션'
    $Mode = @{ '1' = 'run'; '2' = 'robot'; '3' = 'dry'; '' = 'run' }[(Read-Host '  번호').Trim()]
    if (-not $Mode) { Write-Bad '1~3 중에서'; exit 1 }
}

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
    Start-Process $ps -WorkingDirectory $Dir -ArgumentList (@('-NoProfile', '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$File`"") + $Argv)
}
function Invoke-Api([string]$Url, $Body = $null) {
    if ($null -eq $Body) { return Invoke-RestMethod $Url -TimeoutSec 5 }
    return Invoke-RestMethod $Url -Method Post -TimeoutSec 30 -ContentType 'application/json' -Body ($Body | ConvertTo-Json)
}

# 비전 화면의 [시작] 버튼과 같은 요청. 이게 켜져야 PLC 트리거를 받는다
function Start-Bridge([string]$Name, [int]$Port) {
    $api = "http://127.0.0.1:$Port/api/bridge"; $mock = $Mode -eq 'dry'
    try {
        $st = Invoke-Api "$api/status"
        if ($st.running) {
            if (("$($st.command)" -match '--mock') -eq $mock) { Write-Ok "$Name PLC 연결은 이미 켜져 있음"; return }
            Write-Warn "$Name 이(가) 다른 모드로 돌고 있음: $($st.command)"
            if (-not (Read-YesNo '끄고 이 모드로 다시 시작할까요?' $true)) { return }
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
    } catch {
        $why = $_.Exception.Message; if ($_.ErrorDetails.Message) { $why = $_.ErrorDetails.Message }
        Write-Bad "$Name 판정을 시작하지 못함. 화면에서 [시작]: http://127.0.0.1:$Port"; Write-Info $why
    }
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
        if (-not $dir) {
            Write-Bad "'$($s.Branch)' 폴더를 못 찾음. 한 번만 받아서 설치한 뒤 다시:"
            $to = Join-Path (Split-Path -Parent $RepoRoot) "pack-production-$($s.Branch)"
            Write-Info "git clone -b $($s.Branch) https://github.com/intel7-team2/pack-production.git `"$to`""
            Write-Info "그 폴더의 setup 실행. 다른 곳에 있으면: setx PACK_${k}_DIR <폴더>"
            continue
        }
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
    if ($s.Bridge) { Start-Bridge $s.Name $s.Port }
}

# ---------------------------------------------------------------- 로봇 (이 창)
$missing = @($side | Where-Object { $ready -notcontains $_ })
if ($missing.Count) { Write-Step '확인'; Write-Warn "안 켜진 것: $($missing -join ', ')" }
if (-not $robots.Count) { Write-Info '로봇 없는 PC. 이 창은 닫아도 된다'; exit 0 }
if ($missing.Count -and $Mode -eq 'run' -and -not (Read-YesNo '그래도 로봇을 시작할까요? (나머지는 나중에 켜도 된다)' $false)) { exit 0 }

$r = $robots[0]; $p = @{ Mode = $Mode; Speed = $Speed; NoPull = $NoPull; NoHub = $NoHub }
if ($r -eq 'R3') { $p.Mode = @{ run = 'line'; robot = 'robot'; dry = 'sim' }[$Mode] }
elseif ($Mode -eq 'dry') {
    $p.Speed = 1
    $p.Extra = @{ R1 = '--watch 8781 --trays-full'; R2 = '--watch 8782 --cycles 0' }[$r]
}
& (Join-Path $PSScriptRoot $All[$r].File) @p
