@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -Command "$exe = Join-Path (Get-Location) '.venv\Scripts\python.exe'; $owners = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue; foreach ($item in $owners) { $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $item.OwningProcess); if (!$proc) { continue }; $parent = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $proc.ParentProcessId); if (($proc.ExecutablePath -eq $exe -or $parent.ExecutablePath -eq $exe) -and ($proc.CommandLine -like '*uvicorn*app:app*8765*' -or $proc.CommandLine -like '*launch.py*')) { Stop-Process -Id $proc.ProcessId } }"
