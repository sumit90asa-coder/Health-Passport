@echo off
setlocal
set "NGROK_BIN=ngrok"
where ngrok >nul 2>nul
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ngrok.exe" (
    set "NGROK_BIN=%LOCALAPPDATA%\Microsoft\WinGet\Links\ngrok.exe"
  ) else (
    echo [ERROR] ngrok not found. Install it with: winget install Ngrok.Ngrok
    pause
    exit /b 1
  )
)

echo Starting ngrok tunnel to local FastAPI backend on port 8000...
echo Copy the HTTPS Forwarding URL into .env as TWILIO_WEBHOOK_BASE_URL
echo   Incoming Call Webhook : ^<HTTPS_URL^>/api/v1/voice-agent/twilio/incoming
echo   Status Callback URL   : ^<HTTPS_URL^>/api/v1/voice-agent/twilio/status
echo   Media Stream WSS URL  : wss://^<HOST^>/api/v1/voice-agent/twilio/stream
echo.
"%NGROK_BIN%" http 8000
