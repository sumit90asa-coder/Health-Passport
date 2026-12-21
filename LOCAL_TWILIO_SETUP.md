# Local Twilio Calling Agent Setup (Health Passport)

Run the **Health Passport** AI calling agent completely locally — **no cloud backend deployment required**.

```text
Twilio Phone Call
  → Twilio Voice Webhook (HTTPS)
  → ngrok tunnel
  → Local FastAPI Server (:8000)
      → Patient ID validation (PostgreSQL `patients.patient_code`)
      → Existing patient-specific RAG (`answer_question()`)
      → TTS (Sarvam Bulbul or edge-tts fallback) → raw G.711 mu-law 8 kHz
  → Twilio Media Streams WebSocket (WSS)
  → Caller hears the response
```

## 1. Prerequisites
- Python 3.12+ with `backend\.venv` installed
- PostgreSQL 16 running locally on `localhost:5432`
- `ngrok` (`winget install Ngrok.Ngrok` and `ngrok update`)
- A Twilio account with a Voice-capable phone number
- A separate funded Sarvam AI key (`SARVAM_CALLING_API_KEY`) for phone STT/TTS

## 2. Environment Configuration
Copy `.env.example` to `.env` (already gitignored — **never commit `.env`**) and fill in:

| Variable | Description |
|---|---|
| `TWILIO_ACCOUNT_SID` | Your Twilio Account SID (Twilio Console → Account Info) |
| `TWILIO_AUTH_TOKEN` | Your Twilio Auth Token (Twilio Console → Account Info) |
| `TWILIO_PHONE_NUMBER` | Your Twilio Voice phone number (E.164 format, e.g. `+1...`) |
| `TWILIO_WEBHOOK_BASE_URL` | Your current ngrok HTTPS URL (no trailing slash) |
| `TWILIO_WEBHOOK_PATH` | `/api/v1/voice-agent/twilio/incoming` |
| `TWILIO_MEDIA_STREAM_PATH` | `/api/v1/voice-agent/twilio/stream` |
| `TWILIO_VALIDATE_SIGNATURE` | `true` (validates `X-Twilio-Signature` via HMAC-SHA1) |
| `CALLING_DEMO_MODE` | `true` (Patient ID-only access; **blocked** when `APP_ENV=production`) |
| `SARVAM_CALLING_API_KEY` | Separate Sarvam key for calling agent STT/TTS |
| `DATABASE_URL` | Existing PostgreSQL URL (`postgresql+psycopg://...`) |

## 3. Exact Routes
- **Incoming Call Webhook (`POST`)**: `/api/v1/voice-agent/twilio/incoming`
- **Status Callback (`POST`)**: `/api/v1/voice-agent/twilio/status`
- **Media Stream WebSocket (`WSS`)**: `/api/v1/voice-agent/twilio/stream`

## 4. Start Locally (two separate terminals)
1. **Terminal 1 — FastAPI Backend**:
   ```bat
   start_backend.bat
   ```
   Verify `http://127.0.0.1:8000/api/v1/health` returns `{"status":"ok","database":"ok",...}`.
2. **Terminal 2 — ngrok Tunnel**:
   ```bat
   start_ngrok.bat
   ```
   Copy the `Forwarding` HTTPS URL (e.g. `https://xxxx.ngrok-free.app`).
3. Put that HTTPS URL into `.env` as `TWILIO_WEBHOOK_BASE_URL=https://xxxx.ngrok-free.app` and restart `start_backend.bat`.

## 5. Configure Twilio Console
1. Go to **Twilio Console → Phone Numbers → Manage → Active numbers** and click your Twilio number.
2. Under **Voice Configuration → A call comes in**:
   - Select **Webhook**
   - URL: `https://<your-ngrok-host>/api/v1/voice-agent/twilio/incoming`
   - Method: **HTTP POST**
3. Under **Call status changes**:
   - URL: `https://<your-ngrok-host>/api/v1/voice-agent/twilio/status`
   - Method: **HTTP POST**
4. Click **Save configuration**. (The TwiML returned by `/incoming` automatically opens `<Connect><Stream url="wss://<your-ngrok-host>/api/v1/voice-agent/twilio/stream" />`.)

## 6. Manual End-to-End Test Checklist
1. Call your Twilio number from a mobile phone.
2. Hear welcome prompt → press `1` (Hindi), `2` (Marathi), or `3` (English).
3. Enter/speak a synthetic patient's `patient_code` (e.g. `HP-XXXXXX` from the UI badge).
4. Confirm with `1` (yes) or `2` (no).
5. Ask: *"What medicines were prescribed to me?"* or *"When is my follow-up visit?"*
6. Verify the spoken answer matches ONLY that patient's records.
7. Ask about a record belonging to another patient → verify insufficient-evidence reply.
8. Say *"goodbye"* or hang up → verify session is cleared.

## 7. Audio & Provider Notes
- Twilio Media Streams sends/expects **raw G.711 mu-law 8 kHz mono (base64, NO WAV header)**.
- `backend/app/voice_agent/audio_processor.py` converts WAV outputs in-process (`audioop` + `scipy`). If `SARVAM_CALLING_API_KEY` falls back to `edge-tts` MP3, **`ffmpeg` must be on PATH** to transcode MP3 → raw mu-law 8 kHz.
- Language support: `en` (English), `hi` (Hindi), `mr` (Marathi).

## 8. Troubleshooting
- **403 Invalid Twilio signature**: Ensure `TWILIO_WEBHOOK_BASE_URL` in `.env` matches the exact ngrok HTTPS URL configured in Twilio (no trailing slash) and restart the backend.
- **No audio heard on call**: Confirm `SARVAM_CALLING_API_KEY` has credits (or install `ffmpeg` for `edge-tts` MP3 → mu-law fallback).
- **Stop all services**: run `stop_services.bat`.
