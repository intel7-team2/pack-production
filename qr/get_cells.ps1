# battery-db API에서 run 16의 실제 등록 셀 ID를 + 트레이용·− 트레이용으로 뽑아 cell_ids.txt로 저장한다.
# 읽기(read) 키만 있으면 된다. 키는 화면에 안 보이게 입력받고 파일에 남기지 않는다.
#
# 실행 (qr 폴더에서):
#   powershell -ExecutionPolicy Bypass -File .\get_cells.ps1 -Domain <API 도메인>
#
# 고르는 기준 (12/14): 2A 키트(박스, 4셀) 단위로 + 트레이 16셀(4박스), − 트레이 16셀(4박스).
#   + 트레이: -PlusFrom 박스부터 (기본 R0016-PA-24 = 지난번 12셀 PA-24~26을 그대로 두고 다음 박스 4셀 추가)
#   − 트레이: -MinusFrom 박스부터 (비우면 + 트레이 다음 박스부터 이어서)
#   A등급 가득 찬 박스(full·handed_over), 4셀 모두 passed·boxed·in_pack인 박스만 (키트를 쪼개지 않음). 실제 DB 셀만 쓴다.
#   트레이 칸 수를 바꾸려면 -PerTray (DB tray.loaded의 capacity와 같게, 최대 24).
param(
    [Parameter(Mandatory = $true)][string]$Domain,
    [int]$Run = 16,
    [string]$Grade = "A",
    [int]$PerTray = 16,
    [string]$PlusFrom = "R0016-PA-24",
    [string]$MinusFrom = ""
)
$ErrorActionPreference = "Stop"
$sec = Read-Host "API 키 (bdb_...)" -AsSecureString
$key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
$h = @{ "X-API-Key" = $key }
$base = if ($Domain -match '^https?://') { $Domain.TrimEnd('/') } else { "https://$Domain" }   # SSH 터널이면 -Domain http://localhost:8000

$boxes = Invoke-RestMethod -Headers $h "$base/boxes?run_id=$Run&grade=$Grade&limit=1000"
$boxes = @($boxes | Where-Object { $_.status -in @("full", "handed_over") } | Sort-Object box_id)
Write-Host "run $Run, $Grade 등급 가득 찬 박스: $($boxes.Count)개"
if ($boxes.Count -eq 0) { throw "조건에 맞는 박스가 없음 (-Run, -Grade 확인)" }

$used = @{}
$script:nextIndex = 0
# $from 박스부터 순서대로 박스를 열어 $PerTray 셀을 모은다. 이미 쓴 박스는 건너뜀
function Pick([string]$side, [string]$from) {
    $i = 0
    if ($from) {
        $i = -1
        for ($k = 0; $k -lt $boxes.Count; $k++) { if ($boxes[$k].box_id -eq $from) { $i = $k; break } }
        if ($i -lt 0) { throw "$side 시작 박스 $from 이(가) 목록에 없음 (가득 찬 $Grade 등급 박스가 아님?)" }
    }
    $out = @()
    for (; $i -lt $boxes.Count -and $out.Count -lt $PerTray; $i++) {
        $b = $boxes[$i]
        if ($used.ContainsKey($b.box_id)) { continue }
        $d = Invoke-RestMethod -Headers $h "$base/boxes/$($b.box_id)"
        $ok = @($d.cells | Where-Object { $_.status -in @("passed", "boxed", "in_pack") -and $_.cell_id })   # 박스 안 셀은 boxed
        if (-not $ok.Count -or $ok.Count -lt @($d.cells).Count) {   # 키트는 통째로: 불량·폐기 셀이 하나라도 있으면 그 박스는 건너뜀
            Write-Host "  건너뜀: $($b.box_id) (쓸 수 있는 셀 $($ok.Count)/$(@($d.cells).Count))"; continue }
        $used[$b.box_id] = $true
        foreach ($c in $ok) {
            if ($out.Count -ge $PerTray) { break }
            $out += [pscustomobject]@{ side = $side; tray_pos = $out.Count + 1; cell_id = $c.cell_id; box_id = $b.box_id
                                       slot = $c.box_slot; grade = $c.grade; ocv_mv = $c.ocv_mv; ir_mohm = $c.ir_mohm }
        }
    }
    if ($out.Count -lt $PerTray) { Write-Warning "$side 트레이: $($out.Count)셀밖에 못 모음 (목록 끝)" }
    $script:nextIndex = $i
    return ,$out
}

$plus = Pick "+" $PlusFrom
$minusFrom = if ($MinusFrom) { $MinusFrom } elseif ($script:nextIndex -lt $boxes.Count) { $boxes[$script:nextIndex].box_id } else { "" }
if (-not $minusFrom) { throw "- 트레이용 박스가 더 없음 (-MinusFrom 으로 시작 박스 지정)" }
$minus = Pick "-" $minusFrom
$cells = @($plus) + @($minus)

$cells | Format-Table -AutoSize
$cells.cell_id | Set-Content -Encoding ascii (Join-Path $PSScriptRoot "cell_ids.txt")
$cells | Export-Csv -NoTypeInformation -Encoding utf8 (Join-Path $PSScriptRoot "cell_ids_detail.csv")
Write-Host "저장: cell_ids.txt ($($cells.Count)개: + $($plus.Count), - $($minus.Count)), cell_ids_detail.csv (side·tray_pos 포함)"
