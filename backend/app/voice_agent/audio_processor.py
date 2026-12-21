"""Telephony audio helpers (PCM16 / G.711 mu-law 8 kHz <-> 16 kHz & RMS silence check)."""

from __future__ import annotations

import audioop
import io
import math
import shutil
import subprocess
import wave

import numpy as np
from scipy.signal import resample_poly


def mulaw_to_pcm16(mulaw_bytes: bytes) -> bytes:
    """Decode raw G.711 mu-law bytes (8 kHz mono, no header) to 16-bit signed linear PCM."""
    if not mulaw_bytes:
        return b""
    return audioop.ulaw2lin(mulaw_bytes, 2)


def pcm16_to_mulaw(pcm16_bytes: bytes) -> bytes:
    """Encode 16-bit signed linear PCM (8 kHz mono) to raw G.711 mu-law (no header)."""
    if not pcm16_bytes:
        return b""
    return audioop.lin2ulaw(pcm16_bytes, 2)


def audio_bytes_to_mulaw_8k(raw_audio: bytes) -> bytes:
    """Convert WAV or MP3 TTS output to raw G.711 mu-law 8 kHz mono (NO WAV header).

    Used for Twilio Media Streams outbound `media.payload`.
    Returns b"" if conversion is unavailable (e.g. MP3 without ffmpeg).
    """
    if not raw_audio:
        return b""
    # WAV: handle in-process with stdlib wave + scipy + audioop.
    if raw_audio[:4] == b"RIFF":
        with wave.open(io.BytesIO(raw_audio), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
        if sw == 1:
            pcm16 = audioop.lin2lin(frames, 1, 2)
        elif sw == 4:
            pcm16 = audioop.lin2lin(frames, 4, 2)
        else:
            pcm16 = frames
        if ch > 1:
            samples = np.frombuffer(pcm16, dtype=np.int16)
            usable = (samples.size // ch) * ch
            pcm16 = samples[:usable].reshape(-1, ch).mean(axis=1).astype(np.int16).tobytes()
        pcm8k = resample_pcm16(pcm16, sr, 8000)
        return pcm16_to_mulaw(pcm8k)

    # MP3 / other encoded formats (e.g. edge-tts fallback): convert via ffmpeg if installed.
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return b""
    try:
        proc = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-ac",
                "1",
                "-ar",
                "8000",
                "-f",
                "mulaw",
                "pipe:1",
            ],
            input=raw_audio,
            capture_output=True,
            timeout=15,
        )
        return proc.stdout if proc.returncode == 0 else b""
    except Exception:
        return b""


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 8000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return out.getvalue()


def resample_pcm16(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    if not pcm_bytes or src_rate == dst_rate:
        return pcm_bytes
    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    g = math.gcd(src_rate, dst_rate)
    resampled = resample_poly(samples, dst_rate // g, src_rate // g)
    return np.clip(resampled * 32767.0, -32768, 32767).astype(np.int16).tobytes()


def is_silence(pcm16_bytes: bytes, rms_threshold: float = 0.01) -> bool:
    if not pcm16_bytes or len(pcm16_bytes) < 2:
        return True
    samples = np.frombuffer(pcm16_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(samples * samples)))
    return rms < rms_threshold
