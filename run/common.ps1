# run/*.ps1 공통 함수. Windows PowerShell 5.1에서도 돈다 (&&, ?:, ?? 안 씀).
# 원칙: 점검은 알려 주기만 하고 막지 않는다 (라인 독립). 막는 것은 "같은 프로그램이 이미 돌고 있음"뿐.

$ErrorActionPreference = 'Continue'
$script:RepoRoot = Split-Path -Parent $PSScriptRoot
$script:Auto = [bool]$env:PACK_AUTO                # START_*.bat: 글자로 묻지 않고 예/아니오 창만 띄운다
$script:Trouble = @()                              # 마지막 [없음]·[주의] 줄 (창에 이유로 보여 준다)
$script:DefaultHub = 'http://192.168.3.92:8771'   # 브리지 PC (라인 PC .92, 12/16)

function Initialize-Console([string]$Title) {
    try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
    $env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONUNBUFFERED = '1'
    try { $Host.UI.RawUI.WindowTitle = $Title } catch {}
    Write-Host ''
    Write-Host "== $Title ==  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  PC $env:COMPUTERNAME" -ForegroundColor Cyan
}

function Write-Ok([string]$m)   { Write-Host "  [ok]   $m" -ForegroundColor Green }
function Write-Warn([string]$m) { $script:Trouble += $m; Write-Host "  [주의] $m" -ForegroundColor Yellow }
function Write-Bad([string]$m)  { $script:Trouble += $m; Write-Host "  [없음] $m" -ForegroundColor Red }
function Write-Info([string]$m) { Write-Host "         $m" -ForegroundColor DarkGray }
function Write-Step([string]$m) { Write-Host ''; Write-Host "-- $m" -ForegroundColor Cyan }

# 예/아니오(또는 확인) 창. $env:PACK_ANSWER = yes·no 는 시험용 (창 없이 그 답으로)
function Show-Box([string]$Text, [switch]$Ask, [bool]$Default = $false) {
    if ($env:PACK_ANSWER) { Write-Info "[창] $Text -> $env:PACK_ANSWER"; return ($env:PACK_ANSWER -eq 'yes') }
    Add-Type -AssemblyName System.Windows.Forms
    $b = 'OK'; $i = 'Warning'; $d = 'Button1'
    if ($Ask) { $b = 'YesNo'; $i = 'Question'; if (-not $Default) { $d = 'Button2' } }
    $t = '팩 라인'; try { $t = $Host.UI.RawUI.WindowTitle } catch {}
    $f = New-Object Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false; Opacity = 0; StartPosition = 'CenterScreen' }   # 창이 맨 위에 뜨게
    $f.Show(); $f.Activate()
    $r = [Windows.Forms.MessageBox]::Show($f, $Text, $t, $b, $i, $d); $f.Dispose()
    return ("$r" -eq 'Yes')
}

function Wait-Close {
    if ($script:Auto) { $null = Show-Box ((@('시작하지 못했습니다.', '') + @($script:Trouble | Select-Object -Last 3)) -join "`n") }
    else { $null = Read-Host 'Enter로 닫기' }
}

function Read-YesNo([string]$q, [bool]$Default = $false) {
    if ($script:Auto) { return (Show-Box $q -Ask -Default $Default) }
    if ([Console]::IsInputRedirected) { return $false }   # 창 없이 돌릴 때는 아무것도 바꾸지 않는다
    $hint = 'y/N'; if ($Default) { $hint = 'Y/n' }
    $a = Read-Host "$q [$hint]"
    if ([string]::IsNullOrWhiteSpace($a)) { return $Default }
    return ($a.Trim().ToLower() -in @('y', 'yes', 'ㅛ'))
}

function Confirm-Stale([string]$Why, [switch]$Ask) {   # 옛 코드로 실제 로봇을 켜기 전에 한 번 묻는다
    if (-not $Ask -or -not $script:Auto) { return }
    if (-not (Show-Box "최신 코드가 아닙니다.`n$Why`n`n그래도 시작할까요?" -Ask)) { exit 0 }
}

# 저장소를 최신으로. 실패해도 계속 (지금 있는 코드로 돈다).
function Update-Repo([string]$Root, [switch]$NoPull, [string]$WantBranch = '', [switch]$Ask) {
    Write-Step '저장소'
    Push-Location $Root
    try {
        $branch = (git rev-parse --abbrev-ref HEAD 2>$null)
        if (-not $branch) { Write-Warn "git 저장소가 아님: $Root (pull 건너뜀)"; return }
        if ($WantBranch -and $branch -ne $WantBranch) {
            Write-Warn "지금 브랜치 '$branch' (라인 운전은 '$WantBranch')"
            Confirm-Stale "브랜치가 $WantBranch 이(가) 아니라 $branch 입니다." -Ask:$Ask
            if (-not $NoPull -and -not $script:Auto -and -not [Console]::IsInputRedirected -and
                (Read-YesNo "'$WantBranch'로 바꿀까요? (로컬 수정은 stash로 보관)" $false)) {
                git stash push -m "run script $(Get-Date -Format s)" 2>$null | Out-Null
                git switch $WantBranch
                if ($LASTEXITCODE -eq 0) { $branch = $WantBranch } else { Write-Warn '브랜치 전환 실패, 그대로 진행' }
            }
        }
        # 이 PC에서 고친 파일(티칭 좌표 등)이 있으면 pull하지 않는다: 같은 줄을 누가 바꿨으면
        # --autostash가 충돌 표시(<<<<<<<)를 파일에 남겨 스크립트가 아예 안 돈다.
        $dirty = git status --porcelain --untracked-files=no
        if ($NoPull) { Write-Info 'pull 건너뜀 (-NoPull)' }
        elseif ($dirty) {
            Write-Warn '이 PC에서 고친 파일이 있어 pull 건너뜀 (지금 코드로 진행):'
            $dirty | Select-Object -First 6 | ForEach-Object { Write-Info "$_" }
            Write-Info '최신으로 받으려면: 고친 것을 커밋하거나 git stash, 그다음 다시 실행'
            Confirm-Stale '이 PC에서 고친 파일이 있어 새 코드를 받지 않았습니다.' -Ask:$Ask
        } else {
            $out = git pull --ff-only 2>&1
            if ($LASTEXITCODE -eq 0) { Write-Ok "git pull ($branch): $(($out | Select-Object -Last 1))" }
            else { Write-Warn "git pull 실패, 지금 코드로 진행:"; $out | Select-Object -Last 4 | ForEach-Object { Write-Info "$_" }; Confirm-Stale '새 코드를 받지 못했습니다 (인터넷 확인).' -Ask:$Ask }
        }
        Write-Info "커밋 $(git log -1 --format='%h %ad %s' --date=format:'%m/%d %H:%M')"
    } finally { Pop-Location }
}

# 파이썬 고르기: 필요한 모듈이 다 있는 첫 번째. 없으면 설치 명령을 알려 준다.
#   $env:PACK_PY  >  (추가 후보)  >  저장소 .venv  >  py -3.12  >  py -3  >  python
function Find-Python([string[]]$Modules, [string[]]$Extra = @(), [string]$Pip = '') {
    Write-Step '파이썬'
    $cands = New-Object System.Collections.Generic.List[string]
    if ($env:PACK_PY) { $cands.Add($env:PACK_PY) }
    foreach ($e in $Extra) { $cands.Add($e) }
    $cands.Add((Join-Path $script:RepoRoot '.venv\Scripts\python.exe'))
    foreach ($v in @('-3.12', '-3')) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $p = (& py $v -c 'import sys; print(sys.executable)' 2>$null)
            if ($LASTEXITCODE -eq 0 -and $p) { $cands.Add($p.Trim()) }
        }
    }
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd -and $pyCmd.Source -notmatch 'WindowsApps') { $cands.Add($pyCmd.Source) }

    $imports = ($Modules | ForEach-Object { "import $_" }) -join '; '
    if (-not $imports) { $imports = 'pass' }
    $first = $null; $seen = @{}
    foreach ($c in $cands) {
        if (-not $c -or $seen.ContainsKey($c.ToLower()) -or -not (Test-Path $c)) { continue }
        $seen[$c.ToLower()] = $true
        $ver = (& $c -c 'import sys; print(sys.version.split()[0])' 2>$null)
        if (-not $first) { $first = $c }
        $null = & $c -c $imports 2>$null
        if ($LASTEXITCODE -eq 0) { Write-Ok "$c (Python $ver)"; return $c }
        Write-Info "$c (Python $ver): 모듈 부족"
    }
    if (-not $first) { Write-Bad '파이썬을 못 찾음. Python 3.12 설치 후 다시'; return $null }
    $missing = @()
    foreach ($m in $Modules) { $null = & $first -c "import $m" 2>$null; if ($LASTEXITCODE -ne 0) { $missing += $m } }
    Write-Bad "필요한 모듈 없음: $($missing -join ', ')  ($first)"
    if ($Pip) {
        Write-Info "설치: & '$first' -m pip install $Pip"
        if (Read-YesNo '지금 설치할까요?' $true) {
            & $first -m pip install $Pip.Split(' ')
            if ($LASTEXITCODE -eq 0) { Write-Ok '설치 끝'; return $first }
        }
    }
    Write-Warn '모듈 없이 시작하면 바로 멈출 수 있음'
    return $first
}

function Test-Ping([string]$Ip, [int]$Ms = 800) {
    try { return ((New-Object Net.NetworkInformation.Ping).Send($Ip, $Ms).Status -eq 'Success') } catch { return $false }
}

# 포트에 TCP로 붙어 보고 바로 끊는다. 그 프로그램이 곧 붙을 포트에만 쓴다 (다른 장치가 쓰는 MC 포트는 ping만).
function Test-Tcp([string]$Ip, [int]$Port, [int]$Ms = 1500) {
    $c = New-Object Net.Sockets.TcpClient
    try { $t = $c.ConnectAsync($Ip, $Port); return ($t.Wait($Ms) -and $c.Connected) } catch { return $false } finally { $c.Close() }
}

function Test-Device([string]$Name, [string]$Ip, [int]$Port = 0) {
    if (-not (Test-Ping $Ip)) { Write-Bad "$Name $Ip ping 안 됨 (전원·랜선·IP 확인)"; return $false }
    if ($Port -le 0) { Write-Ok "$Name $Ip"; return $true }
    if (Test-Tcp $Ip $Port) { Write-Ok "$Name ${Ip}:$Port"; return $true }
    Write-Warn "$Name ${Ip}:$Port 연결 안 됨 (ping은 됨). 오픈 설정에 포트가 없거나, 이 포트를 다른 프로그램이 이미 잡고 있음"
    return $false
}

# 허브 주소와 토큰. 없으면 허브 없이 돈다 (라인은 그대로, 기록만 이 PC에 남는다).
function Get-HubUrl([switch]$NoHub) {
    Write-Step '허브 (기록 전송, 없어도 라인은 돈다)'
    if ($NoHub) { Write-Info '허브 없이 (-NoHub)'; return '' }
    $url = $env:PACK_HUB_URL
    if (-not $url) { $url = [Environment]::GetEnvironmentVariable('PACK_HUB_URL', 'User') }
    if (-not $url) { $url = $script:DefaultHub }
    if (-not $env:PACK_HUB_TOKEN) { $env:PACK_HUB_TOKEN = [Environment]::GetEnvironmentVariable('PACK_HUB_TOKEN', 'User') }
    if (-not $env:PACK_HUB_TOKEN) {
        Write-Warn 'PACK_HUB_TOKEN이 이 PC에 없음 (허브 PC의 값과 같아야 함)'
        if ($script:Auto -or [Console]::IsInputRedirected) { Write-Info '허브 없이 진행'; return '' }
        $s = Read-Host '토큰 붙여넣기 (Enter = 이번엔 허브 없이)' -AsSecureString
        $t = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
        if (-not $t) { Write-Info '허브 없이 진행'; return '' }
        $env:PACK_HUB_TOKEN = $t
        [Environment]::SetEnvironmentVariable('PACK_HUB_TOKEN', $t, 'User')
        Write-Ok '토큰을 사용자 환경 변수에 저장 (다음부터 묻지 않음)'
    }
    if (Test-Clock $url) { Write-Ok "허브 $url" }
    else { Write-Warn "허브 $url 응답 없음. 그래도 --hub로 시작 (켜지면 밀린 기록을 보낸다)" }
    return $url
}

# 허브에 HTTP로 물어보고 ($true = 응답 있음), 이 PC 시계와 허브 PC 시계 차이를 알려 준다
# (Date 헤더, 1초 단위). 아카데미 망은 NTP가 막혀 있다. 빈 TCP 연결은 허브 로그에 에러를 남겨서 안 쓴다.
function Test-Clock([string]$Url) {
    $resp = $null
    try {
        $req = [Net.WebRequest]::Create("$($Url.TrimEnd('/'))/stations"); $req.Timeout = 2000; $req.KeepAlive = $false
        if ($env:PACK_HUB_TOKEN) { $req.Headers.Add('Authorization', "Bearer $env:PACK_HUB_TOKEN") }
        $resp = $req.GetResponse()
    } catch [Net.WebException] { $resp = $_.Exception.Response } catch { return $false }
    if (-not $resp) { return $false }
    try {
        $d = $resp.Headers['Date']; $resp.Close()
        if (-not $d) { return $true }
        $off = ((Get-Date).ToUniversalTime() - [DateTime]::Parse($d).ToUniversalTime()).TotalSeconds
        $s = [Math]::Round($off, 0)
        if ([Math]::Abs($off) -gt 3) { Write-Warn "이 PC 시계가 허브보다 약 $s 초 다름 (허브가 보정은 하지만, Windows 시간 설정에서 맞추기)" }
        else { Write-Ok "시계 차이 약 $s 초" }
    } catch {}
    return $true
}

# 같은 프로그램이 이미 돌고 있으면 PLC 포트를 잡고 있어서 새 것이 못 붙는다.
function Stop-Duplicate([string]$Pattern) {
    $procs = @(Get-CimInstance Win32_Process -Filter "Name like 'python%' or Name like 'py.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match $Pattern -and $_.ProcessId -ne $PID })
    if (-not $procs.Count) { return $true }
    Write-Warn "이미 돌고 있음 (PLC 포트를 잡고 있을 수 있다):"
    foreach ($p in $procs) { Write-Info "PID $($p.ProcessId)  $($p.CommandLine)" }
    if (Read-YesNo '그 프로그램을 끌까요? (다른 창에서 로봇이 움직이는 중이면 n)' $false) {
        foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Seconds 1; Write-Ok '껐음'; return $true
    }
    return $false
}

# 프로그램 실행. 끝나면 Enter로 다시 시작 (두 번째부터는 $Next 인자: 예) --trays-empty 빼기).
# 보는 화면을 브라우저로 연다 (프로그램이 뜰 때까지 5초 뒤). 로봇 프로그램과 따로 돈다
function Open-Watch([int]$Port) {
    Write-Ok "보는 화면: http://127.0.0.1:$Port"
    Start-Process (Join-Path $PSHOME 'powershell.exe') -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command', "Start-Sleep 5; Start-Process 'http://127.0.0.1:$Port'"
}

function Invoke-Station([string]$Py, [string]$WorkDir, [string[]]$First, [string[]]$Next = $null) {
    if ($null -eq $Next) { $Next = $First }
    $argv = $First; $n = 1; $quick = 0
    while ($true) {
        Write-Step "시작 #$n  ($(Get-Date -Format 'HH:mm:ss'))"
        Write-Info "$Py $($argv -join ' ')"
        if ($script:Auto) { Write-Info '끄기: 이 창 닫기 (로봇은 멈춘 뒤 꺼진다)' } else { Write-Info '멈추기: Ctrl+C' }
        $t0 = Get-Date
        Push-Location $WorkDir
        try { & $Py @argv; $code = $LASTEXITCODE } finally { Pop-Location }
        Write-Host ''
        Write-Host "  끝남 (코드 $code, $(Get-Date -Format 'HH:mm:ss'))" -ForegroundColor Yellow
        if ($script:Auto) {
            if ([Console]::IsInputRedirected -or -not (Show-Box "프로그램이 꺼졌습니다 (코드 $code).`n다시 시작할까요?" -Ask)) { break }
            $argv = $Next; $n++; continue
        }
        if ([Console]::IsInputRedirected) { break }          # 창 없이 돌린 경우 (시험): 한 번만
        if (((Get-Date) - $t0).TotalSeconds -lt 10) { $quick++ } else { $quick = 0 }
        if ($quick -ge 3) {
            Write-Warn '세 번 연달아 10초 안에 끝남. 위 에러를 먼저 보고 고치기'
            $a = Read-Host '  r = 그래도 다시 시작, Enter = 닫기'
            if (-not $a -or $a.Trim().ToLower() -ne 'r') { break }
            $quick = 0
        } else {
            $a = Read-Host '  Enter = 다시 시작, q = 닫기'
            if ($a -and $a.Trim().ToLower() -eq 'q') { break }
        }
        $argv = $Next; $n++
    }
}
