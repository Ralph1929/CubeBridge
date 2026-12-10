' 发送键盘按键到前台窗口，供自动化里关掉原生文件对话框、或把剪贴板内容粘进输入框。
' 用法：cscript //nologo tools\sendkeys.vbs "{ESC}" "^a" "^v" "{ENTER}"
Set sh = CreateObject("WScript.Shell")
If WScript.Arguments.Count = 0 Then
    WScript.Echo "usage: sendkeys.vbs key1 [key2 ...]"
    WScript.Quit 1
End If
For i = 0 To WScript.Arguments.Count - 1
    sh.SendKeys WScript.Arguments(i)
    WScript.Sleep 250
Next
WScript.Echo "sent " & WScript.Arguments.Count & " keys"
