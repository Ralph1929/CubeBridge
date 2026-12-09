@echo off
rem Install LCEDA Pro 4.1.126 into D://lceda-pro
rem Double-click, then click Yes on the UAC prompt that Windows shows.
setlocal
set "INSTALLER=D://installers//lceda-pro-4.1.126.exe"
set "TARGETDIR=D://lceda-pro"
set "LOG=D://installers//install.log"
set "RESULT=D://installers//install-result.txt"

if not exist "%INSTALLER%" (
    echo [ERROR] installer not found: %INSTALLER%
    echo missing_installer > "%RESULT%"
    pause
    exit /b 2
)

echo Installing to %TARGETDIR% , this takes 1-3 minutes ...
"%INSTALLER%" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="%TARGETDIR%" /LOG="%LOG%"
set "CODE=%errorlevel%"

if exist "%TARGETDIR%\lceda-pro.exe" (
    echo [OK] installed: %TARGETDIR%\lceda-pro.exe
    echo success installer_exit=%CODE% > "%RESULT%"
) else (
    echo [FAIL] installer exit code %CODE%, see %LOG%
    echo failed installer_exit=%CODE% > "%RESULT%"
)
echo.
echo Result written to %RESULT%
timeout /t 10 >nul
endlocal
