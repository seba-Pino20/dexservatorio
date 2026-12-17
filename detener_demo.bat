@echo off
setlocal EnableExtensions

rem Cierra el supervisor y el servidor del modo demostracion, con todos sus procesos.
rem No cierra el navegador. Si el sistema esta instalado como tarea, se detiene con Stop-ScheduledTask.

for %%I in ("%~dp0.") do set "ROOT_DIR=%%~fI"
pushd "%ROOT_DIR%" || exit /b 1

set "DEX_PORT="
if exist ".venv\Scripts\python.exe" for /f "usebackq delims=" %%P in (`.venv\Scripts\python.exe -c "from config import settings; print(settings.PORT)"`) do set "DEX_PORT=%%P"

rem Se termina el arbol completo de cada supervisor y servidor de Dexservatorio y se espera a que no quede ninguno
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$mod ='scripts\.(supervisor|iniciar_servidor)'; $procs = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match $mod }); if ($procs.Count -eq 0) { Write-Host 'No hay ninguna demostracion corriendo.' } else { foreach ($p in $procs) { & taskkill.exe /PID $p.ProcessId /T /F 2>&1 | Out-Null }; $end = (Get-Date).AddSeconds(15); do { Start-Sleep -Milliseconds 300; $left = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match $mod }) } while ($left.Count -gt 0 -and (Get-Date) -lt $end); if ($left.Count -gt 0) { Write-Host ('Quedan ' + $left.Count + ' procesos del proyecto.'); exit 1 } else { Write-Host 'Supervisor y servidor cerrados.' } }; if ($env:DEX_PORT) { $l = @(Get-NetTCPConnection -LocalPort ([int]$env:DEX_PORT) -State Listen -ErrorAction SilentlyContinue); if ($l.Count -gt 0) { Write-Host ('El puerto ' + $env:DEX_PORT + ' sigue ocupado por el proceso ' + $l[0].OwningProcess); exit 1 } else { Write-Host ('El puerto ' + $env:DEX_PORT + ' esta libre.') } }"
set "RESULT=%errorlevel%"

popd
exit /b %RESULT%
