param(
    [string]$Action = "tree",
    [string]$Name = "",
    [int]$Index = 0,
    [string]$TitleLike = "lceda",
    [int]$MaxDepth = 4
)

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms

$proc = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.ProcessName -like "*$TitleLike*" } | Select-Object -First 1
if (-not $proc) { Write-Output "NO_WINDOW"; exit 1 }

$root = [System.Windows.Automation.AutomationElement]::FromHandle($proc.MainWindowHandle)
if (-not $root) { Write-Output "NO_UIA"; exit 1 }

function Walk($el, $d) {
    if ($d -gt $MaxDepth) { return }
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
    $child = $walker.GetFirstChild($el)
    while ($child -ne $null) {
        $n = $child.Current.Name
        $t = $child.Current.ControlType.ProgrammaticName
        if ($n) { Write-Output (("  " * $d) + $t + " | " + $n) }
        Walk $child ($d + 1)
        $child = $walker.GetNextSibling($child)
    }
}

switch ($Action) {
    "tree" { Walk $root 0 }
    "click" {
        $cond = New-Object System.Windows.Automation.AndCondition(
            (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $Name)),
            (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button))
        )
        $found = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
        Write-Output ("FOUND " + $found.Count)
        if ($found.Count -eq 0) { exit 2 }
        $el = $found.Item($Index)
        $p = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $p.Invoke()
        Write-Output ("INVOKED " + $Name)
    }
    "clickany" {
        $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $Name)
        $found = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
        Write-Output ("FOUND " + $found.Count)
        if ($found.Count -eq 0) { exit 2 }
        for ($i = 0; $i -lt $found.Count; $i++) {
            $el = $found.Item($i)
            Write-Output ("  [" + $i + "] " + $el.Current.ControlType.ProgrammaticName + " rect=" + $el.Current.BoundingRectangle.ToString())
        }
        $el = $found.Item($Index)
        $el.SetFocus()
        Start-Sleep -Milliseconds 200
        try {
            $p = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
            $p.Invoke()
            Write-Output ("INVOKED-UI " + $Name)
        } catch {
            $r = $el.Current.BoundingRectangle
            Add-Type -AssemblyName System.Drawing
            $code = @'
using System; using System.Runtime.InteropServices;
public class Mouse2 {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
}
'@
            Add-Type -TypeDefinition $code
            $cx = [int]($r.X + $r.Width / 2)
            $cy = [int]($r.Y + $r.Height / 2)
            [Mouse2]::SetCursorPos($cx, $cy) | Out-Null
            Start-Sleep -Milliseconds 120
            [Mouse2]::mouse_event(0x0002, 0, 0, 0, [IntPtr]::Zero)
            Start-Sleep -Milliseconds 60
            [Mouse2]::mouse_event(0x0004, 0, 0, 0, [IntPtr]::Zero)
            Write-Output ("CLICKED-AT " + $cx + "," + $cy)
        }
    }
}
