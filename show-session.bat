@echo off
echo ========================================
echo  Postbank FinTS - Show Session
echo ========================================
echo.

:: Check if uv is installed
where uv >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo ERROR: uv is not installed or not in PATH
    echo Please install uv first: https://docs.astral.sh/uv/getting-started/installation/
    pause
    exit /b 1
)

uv run python -m fintts_postbank.show_session %*
echo.
pause
