# battery-db API에서 run 16의 실제 등록 셀 ID 12개를 뽑아 cell_ids.txt로 저장한다.
# 읽기(read) 키만 있으면 된다. 키는 화면에 안 보이게 입력받고 파일에 남기지 않는다.
#
# 실행 (qr 폴더에서):
#   powershell -ExecutionPolicy Bypass -File .\get_cells.ps1 -Domain <API 도메인>
#
# 고르는 기준: A등급 박스(가득 찬 것) 중 목록 가운데쯤에서 3박스 x 4셀,
#              셀 상태 passed·boxed·in_pack (불량·폐기 제외). 앞번호(첫 박스) 대신 중간 것을 쓴다.
param(
    [Parameter(Mandatory = $true)][string]$Domain,
    [int]$Run = 16,
    [int]$Count = 12,
    [string]$Grade = "A"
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

$start = [Math]::Max(0, [int]($boxes.Count / 2) - 2)     # 가운데쯤부터
$cells = @()
foreach ($b in $boxes[$start..($boxes.Count - 1)] + $boxes[0..([Math]::Max(0, $start - 1))]) {
    $d = Invoke-RestMethod -Headers $h "$base/boxes/$($b.box_id)"
    foreach ($c in $d.cells) {
        if ($c.status -in @("passed", "boxed", "in_pack") -and $c.cell_id) {   # 박스 안 셀은 boxed (passed 아님)
            $cells += [pscustomobject]@{ cell_id = $c.cell_id; box_id = $b.box_id; slot = $c.box_slot
                                         grade = $c.grade; ocv_mv = $c.ocv_mv; ir_mohm = $c.ir_mohm }
        }
    }
    if ($cells.Count -ge $Count) { break }
}
$cells = $cells | Select-Object -First $Count
$cells | Format-Table -AutoSize
$cells.cell_id | Set-Content -Encoding ascii (Join-Path $PSScriptRoot "cell_ids.txt")
$cells | Export-Csv -NoTypeInformation -Encoding utf8 (Join-Path $PSScriptRoot "cell_ids_detail.csv")
Write-Host "저장: cell_ids.txt ($($cells.Count)개), cell_ids_detail.csv"
