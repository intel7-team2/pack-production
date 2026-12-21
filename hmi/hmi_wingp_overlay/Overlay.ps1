$ErrorActionPreference = 'Stop'

$config = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'panel.json') -Raw | ConvertFrom-Json
$panel = [string]$config.panel
$portal = $null
if ($panel -notmatch '^[123]$' -or
    -not [Uri]::TryCreate([string]$config.portal, [UriKind]::Absolute, [ref]$portal) -or
    $portal.Scheme -notin @('http', 'https') -or -not $portal.Host -or
    $portal.UserInfo -or $portal.Query -or $portal.Fragment -or $portal.AbsolutePath -ne '/') {
    throw 'Set panel.json to panel 1, 2 or 3 and the portal base URL, e.g. http://192.168.3.92:8790.'
}

$programPaths = @(${env:ProgramFiles(x86)}, $env:ProgramFiles, $env:LOCALAPPDATA)
$edge = $programPaths | Where-Object { $_ } | ForEach-Object {
    Join-Path $_ 'Microsoft\Edge\Application\msedge.exe'
} | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $edge) { throw 'Microsoft Edge is required on this WinGP panel.' }

$profile = Join-Path $env:LOCALAPPDATA "PackProduction\HMI-$panel"
$position = Join-Path $profile 'overlay-position.txt'
$mutex = [Threading.Mutex]::new($false, "Local\PackProduction.HMI.Overlay.$panel")
$ownsMutex = $false
try {
    try { $ownsMutex = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $ownsMutex = $true }
    if (-not $ownsMutex) { return }

    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    Add-Type @'
using System;
using System.Runtime.InteropServices;

public static class OverlayWindow {
    [StructLayout(LayoutKind.Sequential)]
    public struct Rect { public int Left, Top, Right, Bottom; }

    [DllImport("user32.dll")]
    public static extern bool GetWindowRect(IntPtr window, out Rect rect);

    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr window);

    [DllImport("user32.dll")]
    public static extern bool IsIconic(IntPtr window);

    [DllImport("user32.dll")]
    public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int w, int h, uint flags);
}
'@

    [void][IO.Directory]::CreateDirectory($profile)
    $bounds = [int[]]@(100, 100, 480, 320)
    $initialPosition = if (Test-Path -LiteralPath $position) { $position } else { Join-Path $PSScriptRoot 'position.txt' }
    if (Test-Path -LiteralPath $initialPosition) {
        $saved = [IO.File]::ReadAllText($initialPosition)
        if ($saved -match '^\s*(-?\d{1,5})\s+(-?\d{1,5})\s+(\d{1,4})\s+(\d{1,4})\s*$') {
            $bounds = [int[]]@($Matches[1], $Matches[2], $Matches[3], $Matches[4])
        }
    }
    $rect = [Drawing.Rectangle]::new($bounds[0], $bounds[1], $bounds[2], $bounds[3])
    $area = [Windows.Forms.Screen]::FromRectangle($rect).WorkingArea
    $width = [Math]::Min($area.Width, [Math]::Max(260, $rect.Width))
    $height = [Math]::Min($area.Height, [Math]::Max(160, $rect.Height))
    $left = [Math]::Min($area.Right - $width, [Math]::Max($area.Left, $rect.X))
    $top = [Math]::Min($area.Bottom - $height, [Math]::Max($area.Top, $rect.Y))

    $url = $portal.GetLeftPart([UriPartial]::Authority) + "/hmi/$panel"
    $edgeArgs = "--user-data-dir=`"$profile`" --app=`"$url`" --no-first-run --disable-background-mode"
    $browser = Start-Process -FilePath $edge -ArgumentList $edgeArgs -PassThru
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $window = [IntPtr]::Zero
    while (-not $browser.HasExited -and $watch.Elapsed.TotalSeconds -lt 20) {
        $browser.Refresh()
        $window = $browser.MainWindowHandle
        if ($window -ne [IntPtr]::Zero -and [OverlayWindow]::IsWindowVisible($window)) { break }
        Start-Sleep -Milliseconds 100
    }
    if ($window -eq [IntPtr]::Zero -or -not [OverlayWindow]::IsWindowVisible($window)) {
        throw 'The HMI Edge window did not open. Close any existing overlay for this panel before restarting.'
    }
    $topmost = [IntPtr]::new(-1)
    if (-not [OverlayWindow]::SetWindowPos($window, $topmost, $left, $top, $width, $height, 0x0010)) {
        throw 'Could not position the HMI overlay window.'
    }
    $last = $null
    while (-not $browser.HasExited -and [OverlayWindow]::IsWindowVisible($window)) {
        $visible = New-Object OverlayWindow+Rect
        if (-not [OverlayWindow]::IsIconic($window) -and [OverlayWindow]::GetWindowRect($window, [ref]$visible)) {
            $next = '{0} {1} {2} {3}' -f $visible.Left, $visible.Top, ($visible.Right - $visible.Left), ($visible.Bottom - $visible.Top)
            if ($next -ne $last) {
                [IO.File]::WriteAllText($position, $next)
                $last = $next
            }
        }
        Start-Sleep -Milliseconds 500
    }
} finally {
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
