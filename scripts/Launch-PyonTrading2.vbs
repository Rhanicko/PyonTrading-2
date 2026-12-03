Option Explicit

Dim shell, fso, projectRoot, python, launcher, result
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
projectRoot = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
python = projectRoot & "\.venv\Scripts\pythonw.exe"
launcher = projectRoot & "\scripts\launch.py"

If Not fso.FileExists(python) Or Not fso.FileExists(launcher) Then
  MsgBox "PyonTrading 2 setup is missing. Run setup.bat in:" & vbCrLf & projectRoot, vbCritical, "PyonTrading 2"
  WScript.Quit 1
End If

shell.CurrentDirectory = projectRoot
On Error Resume Next
result = shell.Run(Quote(python) & " " & Quote(launcher) & " --gui", 0, False)
If Err.Number <> 0 Then
  MsgBox "PyonTrading 2 could not start its launcher: " & Err.Description, vbCritical, "PyonTrading 2"
  WScript.Quit 1
End If
On Error GoTo 0

Function Quote(value)
  Quote = Chr(34) & value & Chr(34)
End Function
