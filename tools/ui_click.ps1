param(
    [string]$Action = "info",
    [int]$X = 0,
    [int]$Y = 0,
    [string]$TitleLike = "lceda",
    [string]$Out = "",
    [string]$Key = ""
)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$code = @'
using System;
using System.Runtime.InteropServices;
public class Win32Ui {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
}
'@
Add-Type -TypeDefinition $code

$proc = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.ProcessName -like "*$TitleLike*" } | Select-Object -First 1
if (-not $proc) { Write-Output "NO_WINDOW"; exit 1 }
$h = $proc.MainWindowHandle

$r = New-Object Win32Ui+RECT
[Win32Ui]::GetWindowRect($h, [ref]$r) | Out-Null

switch ($Action) {
    "info" {
        $screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
        Write-Output ("screen=" + $screen.Width + "x" + $screen.Height + " win=(" + $r.Left + "," + $r.Top + ")-(" + $r.Right + "," + $r.Bottom + ") size=" + ($r.Right-$r.Left) + "x" + ($r.Bottom-$r.Top))
    }
    "maximize" {
        [Win32Ui]::SetForegroundWindow($h) | Out-Null
        [Win32Ui]::ShowWindow($h, 3) | Out-Null
        Start-Sleep -Milliseconds 900
        Write-Output "MAXIMIZED"
    }
    "click" {
        [Win32Ui]::SetForegroundWindow($h) | Out-Null
        Start-Sleep -Milliseconds 300
        $px = $r.Left + $X
        $py = $r.Top + $Y
        [Win32Ui]::SetCursorPos($px, $py) | Out-Null
        Start-Sleep -Milliseconds 200
        [Win32Ui]::mouse_event(0x0002, 0, 0, 0, [IntPtr]::Zero)
        Start-Sleep -Milliseconds 60
        [Win32Ui]::mouse_event(0x0004, 0, 0, 0, [IntPtr]::Zero)
        Start-Sleep -Milliseconds 700
        Write-Output ("CLICK " + $px + "," + $py)
    }
    "key" {
        [Win32Ui]::SetForegroundWindow($h) | Out-Null
        Start-Sleep -Milliseconds 300
        [System.Windows.Forms.SendKeys]::SendWait($Key)
        Start-Sleep -Milliseconds 700
        Write-Output ("KEY " + $Key)
    }
    "shot" {
        [Win32Ui]::ShowWindow($h, 9) | Out-Null
        [Win32Ui]::SetForegroundWindow($h) | Out-Null
        Start-Sleep -Milliseconds 800
        $w = $r.Right - $r.Left
        $hh = $r.Bottom - $r.Top
        $bmp = New-Object System.Drawing.Bitmap($w, $hh)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
        $dir = Split-Path -Parent $Out
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        $bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose()
        Write-Output ("SHOT " + $Out + " " + $w + "x" + $hh)
    }
}
