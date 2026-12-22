<#
Registra en el Programador de tareas de Windows dos tareas para el usuario actual:
  Dexservatorio Servidor   supervisor del servidor
  Dexservatorio Navegador  Edge en modo quiosco
Las dos se inician al iniciar sesion, con 15 segundos de retraso, y corren sin ventana.
Las tareas no contienen direcciones de video. El origen se lee del archivo cifrado del usuario
(scripts.configurar_origen) o de la variable de entorno DEXSERVATORIO_VIDEO_SOURCE.

Uso desde la raiz del repositorio:
  powershell -ExecutionPolicy Bypass -File scripts\instalar_tarea.ps1 -Probar
  powershell -ExecutionPolicy Bypass -File scripts\instalar_tarea.ps1
#>
param(
    [switch]$Probar,        # muestra lo que haria, sin registrar nada
    [switch]$SoloServidor   # no registra la tarea del navegador
)

$ErrorActionPreference = 'Stop'

# La raiz se calcula desde la ubicacion del script, no hay rutas escritas
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
$user = "$env:USERDOMAIN\$env:USERNAME"
$delay = 'PT15S'

$tasks = @(
    @{ Name = 'Dexservatorio Servidor';  Module = 'scripts.supervisor'
       Description = 'Inicia el supervisor del servidor de Dexservatorio. No contiene direcciones de video.' },
    @{ Name = 'Dexservatorio Navegador'; Module = 'scripts.navegador_quiosco'
       Description = 'Abre Microsoft Edge en modo quiosco con la interfaz de Dexservatorio.' }
)
if ($SoloServidor) { $tasks = @($tasks[0]) }

# Revisiones previas. Lo que es un error corta el script y lo que falta pero no impide instalar solo avisa
if (-not (Test-Path $pythonw)) {
    throw "No se encontro $pythonw. Ejecute primero instalar_requisitos.bat"
}
foreach ($module in $tasks.Module) {
    if (-not (Test-Path (Join-Path $root ($module.Replace('.', '\') + '.py')))) {
        throw "No se encontro el modulo $module"
    }
}
# Carpeta de datos: DEXSERVATORIO_DATOS si esta definida y, si no, %LOCALAPPDATA%\Dexservatorio
$datos = [Environment]::ExpandEnvironmentVariables([string]$env:DEXSERVATORIO_DATOS)
if ([string]::IsNullOrWhiteSpace($datos)) {
    $datos = Join-Path $env:LOCALAPPDATA 'Dexservatorio'
}
elseif (-not [IO.Path]::IsPathRooted($datos)) {
    $datos = Join-Path $root $datos
}
if ($env:DEXSERVATORIO_DATOS -and -not [Environment]::GetEnvironmentVariable('DEXSERVATORIO_DATOS', 'User')) {
    Write-Warning 'DEXSERVATORIO_DATOS esta definida solo en esta consola y la tarea no la vera. Definala como variable de entorno del usuario.'
}
$origenCifrado = Test-Path (Join-Path $datos 'origen.bin')
$origenVariable = [Environment]::GetEnvironmentVariable('DEXSERVATORIO_VIDEO_SOURCE', 'User')
if (-not $origenCifrado -and -not $origenVariable) {
    Write-Warning 'No hay origen del video guardado. Ejecute: .venv\Scripts\python.exe -m scripts.configurar_origen'
}
if (-not (Test-Path (Join-Path $root 'models\modelo_aves_humedal.pt'))) {
    Write-Warning 'Falta el modelo en models\modelo_aves_humedal.pt'
}
if (-not (Test-Path (Join-Path $root 'frontend\dist\index.html'))) {
    Write-Warning 'Falta compilar la interfaz (npm run build dentro de frontend)'
}

foreach ($task in $tasks) {
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument "-m $($task.Module)" -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $trigger.Delay = $delay
    # Con el mismo usuario que inicia sesion, porque el origen cifrado solo lo puede leer ese usuario
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    # Sin limite de tiempo, una sola copia a la vez y reintento si la tarea falla
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    $definition = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal `
        -Settings $settings -Description $task.Description

    if ($Probar) {
        Write-Host "Tarea: $($task.Name)"
        Write-Host "  Programa:   $pythonw"
        Write-Host "  Argumentos: -m $($task.Module)"
        Write-Host "  Carpeta:    $root"
        Write-Host "  Datos:      $datos"
        Write-Host "  Inicio:     al iniciar sesion de $user, con retraso de 15 segundos"
        Write-Host '  Ventana:    ninguna (pythonw)'
    }
    else {
        Register-ScheduledTask -TaskName $task.Name -InputObject $definition -Force | Out-Null
        Write-Host "Tarea registrada: $($task.Name)"
    }
}

if ($Probar) {
    Write-Host 'Modo -Probar: no se registro nada.'
}
else {
    Write-Host ''
    Write-Host 'Para probar sin reiniciar el equipo:'
    Write-Host "  Start-ScheduledTask -TaskName 'Dexservatorio Servidor'"
    Write-Host "  Get-ScheduledTaskInfo -TaskName 'Dexservatorio Servidor'"
    Write-Host "  Stop-ScheduledTask -TaskName 'Dexservatorio Servidor'"
    Write-Host 'Para quitarlas: scripts\quitar_tarea.ps1'
}
