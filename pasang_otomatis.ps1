# Menyalakan dashboard otomatis saat masuk Windows. Mematikan: hapus "Dashboard Trader.lnk" di folder Startup (shell:startup).
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Dashboard Trader.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = "$env:LOCALAPPDATA\Programs\Python\Python312\pythonw.exe"
$s.Arguments = 'app.py --tanpa-browser'
$s.WorkingDirectory = $PSScriptRoot
$s.Save()
Get-Item $lnk | Select-Object FullName, Length
