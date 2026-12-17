<#
Quita del Programador de tareas las tareas de Dexservatorio (la del servidor y la del navegador).
Si estan corriendo, las detiene antes. No borra los logs, el origen cifrado ni el perfil del navegador.

Uso desde la raiz del repositorio:
  powershell -ExecutionPolicy Bypass -File scripts\quitar_tarea.ps1 -Probar
  powershell -ExecutionPolicy Bypass -File scripts\quitar_tarea.ps1
#>
param(
    [switch]$Probar   # muestra lo que haria, sin quitar nada
)

$ErrorActionPreference = 'Stop'
$names = @('Dexservatorio Navegador', 'Dexservatorio Servidor')

foreach ($name in $names) {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if (-not $task) {
        Write-Host "No existe la tarea '$name'"
        continue
    }
    if ($Probar) {
        Write-Host "Se quitaria la tarea '$name' (estado: $($task.State))"
        continue
    }
    if ($task.State -eq 'Running') {
        Stop-ScheduledTask -TaskName $name
    }
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host "Tarea quitada: $name"
}

if ($Probar) {
    Write-Host 'Modo -Probar: no se quito nada.'
}
else {
    Write-Host 'Los logs, el origen cifrado y el perfil del navegador siguen en la carpeta de datos (por defecto %LOCALAPPDATA%\Dexservatorio).'
}
