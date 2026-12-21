@echo off
echo Stopping uvicorn and ngrok processes...
taskkill /F /IM ngrok.exe >nul 2>nul
taskkill /F /IM uvicorn.exe >nul 2>nul
echo Done.
