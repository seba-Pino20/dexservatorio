@echo off
rem atajo de siempre, instala con pytorch solo para cpu aunque el pc tenga gpu
rem acepta lo mismo que instalar_requisitos.bat, por ejemplo la ruta de un python.exe o /probar
call "%~dp0instalar_requisitos.bat" /cpu %*
exit /b %errorlevel%
