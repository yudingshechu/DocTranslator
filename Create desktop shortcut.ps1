# Creates a "DocTranslator" shortcut on the desktop that starts the app.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'DocTranslator.lnk'
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
$s.TargetPath = Join-Path $here 'DocTranslator.bat'
$s.WorkingDirectory = $here
$s.IconLocation = (Join-Path $here 'assets\icon.ico') + ',0'
$s.WindowStyle = 1
$s.Description = 'Translate PDF / EPUB / Markdown with an LLM'
$s.Save()
Write-Host "Shortcut created: $lnk"
