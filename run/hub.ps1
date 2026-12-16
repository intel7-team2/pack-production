# 팩 라인 허브 (브리지) - 라인 PC .92. run\hub.bat 더블클릭, 또는:
#   .\run\hub.ps1                     실물 PLC, 스테이션 보고는 LAN에서 받음, 라인 화면은 이 PC만
#   .\run\hub.ps1 -ScreenOnLan        라인 화면(8770)도 다른 PC에서 열림
#   .\run\hub.ps1 -Purpose demo       12/22 실운전 값 (기본은 설정 파일의 "test")
#   .\run\hub.ps1 -Fake               가짜 라인 (집에서, DB로 안 보냄)
param(
    [string]$Purpose = '',
    [switch]$ScreenOnLan,
    [switch]$Fake,
    [switch]$NoPull,
    [string]$Extra = ''          # 파이썬 스크립트에 그대로 넘길 인자, 예: -Extra "--cycles 1"
)
. "$PSScriptRoot\common.ps1"
$Rest = @(); if ($Extra.Trim()) { $Rest = @($Extra.Trim() -split '\s+') }
Initialize-Console '팩 라인 허브 · 브리지'
$cfg = 'bridge/config/pack_line.toml'

Update-Repo $RepoRoot -NoPull:$NoPull -WantBranch 'main'
$py = Find-Python -Modules @('tomllib')
if (-not $py) { Read-Host 'Enter로 닫기'; exit 1 }
$v = & $py -c 'import sys; print(sys.version_info >= (3, 11))'
if ($v -ne 'True') { Write-Bad 'Python 3.11 이상 필요 (tomllib)'; Read-Host 'Enter로 닫기'; exit 1 }

if (-not (Stop-Duplicate '-m bridge( |$)')) { Read-Host 'Enter로 닫기'; exit 1 }
foreach ($p in 8770, 8771) {
    if (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) { Write-Warn "포트 $p 를 이미 누가 쓰고 있음 (예전 브리지 창?)" }
}

$a = @('-m', 'bridge', '--config', $cfg)
if ($Fake) { $a += '--fake' }
else {
    Write-Step 'DB 키 (없으면 이벤트는 bridge\logs\outbox에 쌓였다가 키가 생기면 보냄)'
    foreach ($n in 'BATTERY_API_URL', 'BATTERY_API_KEY') {
        if (-not (Get-Item "env:$n" -ErrorAction SilentlyContinue)) {
            $u = [Environment]::GetEnvironmentVariable($n, 'User'); if ($u) { Set-Item "env:$n" $u }
        }
        if (Get-Item "env:$n" -ErrorAction SilentlyContinue) { Write-Ok $n } else { Write-Bad "$n 없음 (사용자 환경 변수에 넣기)" }
    }

    Write-Step '스테이션 보고 (:8771, 로봇·비전 PC에서 들어옴)'
    if (-not $env:PACK_HUB_TOKEN) { $env:PACK_HUB_TOKEN = [Environment]::GetEnvironmentVariable('PACK_HUB_TOKEN', 'User') }
    if ($env:PACK_HUB_TOKEN) {
        $a += @('--stations-host', '0.0.0.0'); Write-Ok 'PACK_HUB_TOKEN 있음 -> LAN에서 받음'
        $fw = Get-NetFirewallPortFilter -Protocol TCP -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -eq '8771' }
        if ($fw) { Write-Ok '방화벽 8771 규칙 있음' } else { Write-Warn '방화벽 8771 인바운드 규칙을 못 찾음 (다른 PC 보고가 막힐 수 있다)' }
    } else { Write-Warn 'PACK_HUB_TOKEN 없음 -> 이 PC 안에서만 받음 (스테이션 PC 보고는 안 들어옴)' }
    if ($ScreenOnLan) { $a += @('--live-host', '0.0.0.0'); Write-Info '라인 화면 LAN에 열림' }
    if ($Purpose) { $a += @('--purpose', $Purpose) }
    else {
        $cur = (Select-String -Path (Join-Path $RepoRoot $cfg) -Pattern '^purpose\s*=\s*"([^"]*)"' | Select-Object -First 1).Matches.Groups[1].Value
        Write-Info "run purpose = `"$cur`" (12/22 실운전은 -Purpose 로)"
    }

    Write-Step 'PLC 5대 (ping만, MC 포트는 브리지가 붙는다)'
    $plcs = [ordered]@{ '.150 R1' = '192.168.3.150'; '.140 V1' = '192.168.3.140'; '.130 R2·V2' = '192.168.3.130'; '.120 전압' = '192.168.3.120'; '.110 R3' = '192.168.3.110' }
    foreach ($k in $plcs.Keys) { $null = Test-Device $k $plcs[$k] }

    Write-Step '번지 점검 (설정 태그 vs 최신 래더)'
    Push-Location $RepoRoot
    $out = & $py -m bridge.check_tags 2>&1
    Pop-Location
    $out | Select-Object -Last 6 | ForEach-Object { Write-Info "$_" }
}
if ($Rest) { $a += $Rest }

Write-Step '열기'
Write-Info '라인 화면 http://127.0.0.1:8770/   MES http://127.0.0.1:8770/mes'
Invoke-Station $py $RepoRoot $a
