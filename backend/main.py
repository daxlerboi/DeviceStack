from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from scipy.io import wavfile
from scipy.signal import correlate, correlation_lags
from starlette.background import BackgroundTask

app = FastAPI(title="DeviceStack Audio Service", version="0.3.0")
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_DURATION_SECONDS = 20 * 60
RATE_LIMIT_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60
_request_times: dict[str, deque[float]] = defaultdict(deque)


def parse_origins(raw: str) -> list[str]:
    origins: list[str] = []
    for value in raw.split(","):
        origin = value.strip()
        if not origin:
            continue
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(f"Invalid CORS origin: {origin!r}")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("Non-local CORS origins must use HTTPS.")
        origins.append(f"{parsed.scheme}://{parsed.netloc}")
    return origins


origins = parse_origins(
    os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def limit_expensive_requests(request: Request, call_next):
    if request.method == "POST" and request.url.path in {"/api/codec/aac128", "/api/analyze"}:
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_UPLOAD_BYTES + 1024 * 1024:
            return JSONResponse({"detail": "Upload exceeds 100 MB."}, status_code=413)
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        history = _request_times[client_ip]
        while history and now - history[0] >= RATE_LIMIT_WINDOW_SECONDS:
            history.popleft()
        if len(history) >= RATE_LIMIT_REQUESTS:
            return JSONResponse(
                {"detail": "Rate limit exceeded. Try again in one minute."},
                status_code=429,
                headers={"Retry-After": str(RATE_LIMIT_WINDOW_SECONDS)},
            )
        history.append(now)
    return await call_next(request)


@app.get("/health")
def health():
    return {"ok": True, "ffmpeg": shutil.which("ffmpeg") is not None}


def probe_audio(path: Path) -> dict:
    if not shutil.which("ffprobe"):
        raise HTTPException(status_code=503, detail="FFprobe is not installed on the audio service.")
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=channels,sample_rate,duration",
             "-of", "json", str(path)],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
        )
        streams = json.loads(result.stdout.decode("utf-8")).get("streams", [])
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="Audio metadata inspection timed out.") from exc
    except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail="Upload is not a valid supported audio file.") from exc
    if not streams:
        raise HTTPException(status_code=422, detail="No audio stream found.")
    stream = streams[0]
    try:
        metadata = {
            "channels": int(stream.get("channels", 0)),
            "sample_rate": int(stream.get("sample_rate", 0)),
            "duration": float(stream.get("duration", 0)),
        }
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Audio metadata is invalid or incomplete.") from exc
    if metadata["channels"] < 1 or metadata["sample_rate"] < 1:
        raise HTTPException(status_code=422, detail="Audio metadata is invalid or incomplete.")
    if not np.isfinite(metadata["duration"]) or not 0 < metadata["duration"] <= MAX_DURATION_SECONDS:
        raise HTTPException(status_code=400, detail="Audio duration must be between 0 and 20 minutes.")
    return metadata


def read_upload(file: UploadFile) -> bytes:
    payload = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds 100 MB.")
    if not payload:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    return payload


def align_decoded(decoded: np.ndarray, reference: np.ndarray, sample_rate: int) -> tuple[np.ndarray, int]:
    """Align decoded PCM using normalized correlation summed across active channels."""
    if decoded.ndim == 1:
        decoded = decoded[:, None]
    if reference.ndim == 1:
        reference = reference[:, None]
    channels = min(decoded.shape[1], reference.shape[1])
    max_lag = min(sample_rate // 3, max(len(decoded), len(reference)) - 1)
    window = min(sample_rate * 5, len(decoded), len(reference))
    if window < sample_rate // 2:
        raise ValueError("Audio is too short for reliable codec alignment")

    combined = None
    active_channels = 0
    for channel in range(channels):
        decoded_channel = decoded[:window, channel].astype(np.float64, copy=False)
        reference_channel = reference[:window, channel].astype(np.float64, copy=False)
        decoded_channel = decoded_channel - decoded_channel.mean()
        reference_channel = reference_channel - reference_channel.mean()
        energy = np.sqrt(np.dot(decoded_channel, decoded_channel) * np.dot(reference_channel, reference_channel))
        if not np.isfinite(energy) or energy < 1e-12:
            continue
        correlation = correlate(decoded_channel, reference_channel, mode="full", method="fft") / energy
        combined = correlation if combined is None else combined + correlation
        active_channels += 1

    if combined is None or active_channels == 0:
        raise ValueError("Audio has insufficient signal for reliable codec alignment")
    lags = correlation_lags(window, window, mode="full")
    valid = np.abs(lags) <= max_lag
    lag = int(lags[valid][np.argmax(combined[valid])])

    target_len = len(reference)
    aligned = np.zeros((target_len, channels), dtype=np.float32)
    decoded_start = max(lag, 0)
    target_start = max(-lag, 0)
    count = min(target_len - target_start, len(decoded) - decoded_start)
    if count > 0:
        aligned[target_start:target_start + count] = decoded[decoded_start:decoded_start + count, :channels]
    return aligned, lag


@app.post("/api/codec/aac128")
def render_aac128(
    file: UploadFile = File(...),
    sample_rate: int = Form(...),
    channels: int = Form(...),
    target_samples: int = Form(...),
):
    if sample_rate < 22050 or sample_rate > 192000:
        raise HTTPException(status_code=400, detail="Unsupported sample rate.")
    if channels not in (1, 2):
        raise HTTPException(status_code=400, detail="Only mono or stereo masters are supported.")
    if target_samples < sample_rate or target_samples > sample_rate * MAX_DURATION_SECONDS:
        raise HTTPException(status_code=400, detail="Audio duration must be between 1 second and 20 minutes.")

    payload = read_upload(file)
    # The browser sends a float-PCM WAV. Reject arbitrary containers before FFmpeg.
    if not (payload[:4] in {b"RIFF", b"RF64"} and payload[8:12] == b"WAVE"):
        raise HTTPException(status_code=415, detail="AAC endpoint expects a valid WAV upload.")
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=503, detail="FFmpeg is not installed on the audio service.")

    with tempfile.TemporaryDirectory(prefix="devicestack-") as temp:
        root = Path(temp)
        source_wav = root / "source.wav"
        source_raw = root / "source.f32"
        encoded = root / "encoded.m4a"
        decoded_raw = root / "decoded.f32"
        aligned_wav = root / "aac128-aligned.wav"
        source_wav.write_bytes(payload)
        metadata = probe_audio(source_wav)
        if metadata["channels"] != channels or metadata["sample_rate"] != sample_rate:
            raise HTTPException(status_code=422, detail="WAV channel count or sample rate does not match the submitted metadata.")
        if abs(metadata["duration"] - target_samples / sample_rate) > 0.1:
            raise HTTPException(status_code=422, detail="WAV duration does not match the submitted sample count.")

        def run(args: list[str]):
            try:
                subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
            except subprocess.TimeoutExpired as exc:
                raise HTTPException(status_code=504, detail="Audio codec render timed out.") from exc
            except subprocess.CalledProcessError as exc:
                detail = exc.stderr.decode("utf-8", errors="replace")[-1600:]
                raise HTTPException(status_code=422, detail=f"FFmpeg failed: {detail}") from exc

        base = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
        run(base + ["-i", str(source_wav), "-map", "0:a:0", "-vn", "-ac", str(channels),
                    "-ar", str(sample_rate), "-f", "f32le", "-acodec", "pcm_f32le", str(source_raw)])
        reference = np.fromfile(source_raw, dtype="<f4").reshape(-1, channels)
        if len(reference) != target_samples:
            fixed = np.zeros((target_samples, channels), dtype=np.float32)
            fixed[:min(target_samples, len(reference))] = reference[:min(target_samples, len(reference))]
            reference = fixed
            reference.tofile(source_raw)
        run(base + ["-f", "f32le", "-ar", str(sample_rate), "-ac", str(channels), "-i", str(source_raw),
                    "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "128k", "-movflags", "+faststart", str(encoded)])
        run(base + ["-i", str(encoded), "-map", "0:a:0", "-vn", "-ac", str(channels), "-ar", str(sample_rate),
                    "-f", "f32le", "-acodec", "pcm_f32le", str(decoded_raw)])
        decoded = np.fromfile(decoded_raw, dtype="<f4").reshape(-1, channels)
        try:
            aligned, lag = align_decoded(decoded, reference, sample_rate)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wavfile.write(aligned_wav, sample_rate, aligned.astype(np.float32))
        fd, response_name = tempfile.mkstemp(prefix="devicestack-response-", suffix=".wav")
        os.close(fd)
        response_path = Path(response_name)
        shutil.copyfile(aligned_wav, response_path)

    return FileResponse(
        response_path, media_type="audio/wav", filename="devicestack-aac128-aligned.wav",
        headers={"X-Codec": "AAC-LC 128 kbps", "X-Alignment-Samples": str(lag)},
        background=BackgroundTask(response_path.unlink, missing_ok=True),
    )


def parse_loudnorm_stats(log: str):
    """Extract FFmpeg loudnorm's final JSON measurement block."""
    objects = re.findall(r"\{[^{}]*\}", log, flags=re.DOTALL)
    for candidate in reversed(objects):
        try:
            parsed = json.loads(candidate)
            required = ("input_i", "input_tp", "input_lra", "input_thresh")
            if all(key in parsed for key in required):
                values = {key: float(parsed[key]) for key in required}
                if all(np.isfinite(value) for value in values.values()):
                    return values
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    return None


@app.post("/api/analyze")
def analyze_audio(file: UploadFile = File(...)):
    """Measure integrated LUFS, LRA and true peak via FFmpeg's EBU R128 filter."""
    payload = read_upload(file)
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=503, detail="FFmpeg is not installed on the audio service.")
    with tempfile.TemporaryDirectory(prefix="devicestack-analysis-") as temp:
        source = Path(temp) / "source-audio"
        source.write_bytes(payload)
        metadata = probe_audio(source)
        if metadata["channels"] not in (1, 2):
            raise HTTPException(status_code=400, detail="Standards analysis currently supports mono or stereo only.")
        try:
            result = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(source), "-map", "0:a:0", "-vn",
                 "-af", "loudnorm=I=-23:TP=-1:LRA=7:linear=false:print_format=json", "-f", "null", "-"],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(status_code=504, detail="Audio analysis timed out.") from exc
        except subprocess.CalledProcessError as exc:
            detail = exc.stderr.decode("utf-8", errors="replace")[-1600:]
            raise HTTPException(status_code=422, detail=f"FFmpeg analysis failed: {detail}") from exc

        stats = parse_loudnorm_stats(result.stderr.decode("utf-8", errors="replace"))
        if stats is None:
            raise HTTPException(status_code=422, detail="FFmpeg did not return complete loudness measurements.")
        if stats["input_i"] <= -99.0:
            raise HTTPException(status_code=422, detail="The audio is silent or too quiet for meaningful integrated loudness.")
        return {
            "integrated_lufs": stats["input_i"],
            "true_peak_dbtp": stats["input_tp"],
            "loudness_range_lu": stats["input_lra"],
            "relative_gate_lufs": stats["input_thresh"],
            "standard": "EBU R128 / ITU-R BS.1770 via FFmpeg loudnorm",
            "note": "Measurement only; no normalization or mastering recommendation is applied.",
        }
