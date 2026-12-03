@echo off
rem Dev launcher: start Vite on 5173, wait until ready, then launch Electron.
rem The backend is spawned and stopped by the Electron main process.
rem Missing dependencies are reported, never installed automatically.
rem Messages stay ASCII so a GBK console does not mangle them.

setlocal enabledelayedexpansion

cd /d "%~dp0.."
set "ROOT_DIR=%CD%"
set "FRONTEND_DIR=%ROOT_DIR%\frontend"
set "FRONTEND_PORT=5173"
set "READY_TIMEOUT=30"

where node >nul 2>nul || (echo [error] node not found. Install Node.js first.& exit /b 1)
where npm >nul 2>nul || (echo [error] npm not found. Install Node.js first.& exit /b 1)
where curl >nul 2>nul || (echo [error] curl not found.& exit /b 1)

if not exist "%ROOT_DIR%\backend\.venv" (
  echo [error] backend\.venv missing. Run: cd backend ^&^& uv sync
  exit /b 1
)
if not exist "%FRONTEND_DIR%\node_modules" (
  echo [error] frontend\node_modules missing. Run: cd frontend ^&^& npm install
  exit /b 1
)
if not exist "%FRONTEND_DIR%\node_modules\electron\dist" (
  echo [error] Electron runtime missing. Run: cd frontend ^&^& npm install
  exit /b 1
)

netstat -ano | findstr /R /C:":%FRONTEND_PORT% .*LISTENING" >nul && (
  echo [error] port %FRONTEND_PORT% is already in use.
  exit /b 1
)

echo [info] starting Vite on http://127.0.0.1:%FRONTEND_PORT%
pushd "%FRONTEND_DIR%"
start "agent-manager-vite" /min /b cmd /c "npm run dev"

set /a TRIES=0
:wait_ready
curl -s -o nul "http://127.0.0.1:%FRONTEND_PORT%/"
if not errorlevel 1 goto vite_ready
set /a TRIES+=1
if %TRIES% GEQ %READY_TIMEOUT% goto vite_timeout
timeout /t 1 /nobreak >nul
goto wait_ready

:vite_timeout
echo [error] Vite did not become ready in %READY_TIMEOUT%s.
call :stop_vite
popd
exit /b 1

:vite_ready
echo [info] building main process and launching Electron
call npm run build:electron
call npx electron .
call :stop_vite
popd
exit /b 0

:stop_vite
taskkill /FI "WINDOWTITLE eq agent-manager-vite*" /T /F >nul 2>nul
exit /b 0
