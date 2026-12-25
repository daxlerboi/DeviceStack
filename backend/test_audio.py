import io
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy.io import wavfile

from main import align_decoded, app, parse_loudnorm_stats

client = TestClient(app)


def make_tone(sample_rate=48000, duration=2, channels=2):
    time_axis = np.arange(sample_rate * duration, dtype=np.float32) / sample_rate
    tone = (0.2 * np.sin(2 * np.pi * 997 * time_axis)).astype(np.float32)
    return np.column_stack([tone * (1 - channel * 0.15) for channel in range(channels)])


def wav_bytes(samples, sample_rate=48000):
    buffer = io.BytesIO()
    wavfile.write(buffer, sample_rate, samples.astype(np.float32))
    return buffer.getvalue()


def test_alignment_uses_audible_right_channel_when_left_is_silent():
    rng = np.random.default_rng(19)
    right = rng.normal(0, 0.1, 48000 * 3).astype(np.float32)
    reference = np.column_stack((np.zeros_like(right), right))
    delay = 777
    delayed = np.vstack((np.zeros((delay, 2), np.float32), reference[:-delay]))
    aligned, lag = align_decoded(delayed, reference, 48000)
    assert lag == delay
    assert aligned.shape == reference.shape
    assert np.corrcoef(aligned[2000:-2000, 1], reference[2000:-2000, 1])[0, 1] > 0.999


def test_alignment_combines_information_from_both_channels():
    rng = np.random.default_rng(21)
    reference = rng.normal(0, 0.1, (48000 * 3, 2)).astype(np.float32)
    reference[:, 0] *= 0.00001
    delay = 1024
    decoded = np.vstack([np.zeros((delay, 2), np.float32), reference[:-delay]])
    aligned, lag = align_decoded(decoded, reference, 48000)
    assert lag == delay
    assert np.corrcoef(aligned[2000:-2000, 1], reference[2000:-2000, 1])[0, 1] > 0.999


def test_parse_loudnorm_stats_extracts_measurements():
    log = '''ffmpeg banner
    {
      "input_i" : "-8.42",
      "input_tp" : "-0.31",
      "input_lra" : "4.20",
      "input_thresh" : "-18.50",
      "output_i" : "-23.00"
    }
    '''
    assert parse_loudnorm_stats(log) == {
        "input_i": -8.42, "input_tp": -0.31, "input_lra": 4.2, "input_thresh": -18.5,
    }


def test_parse_loudnorm_stats_rejects_missing_or_nonfinite_values():
    assert parse_loudnorm_stats('{"input_i":"-12"}') is None
    assert parse_loudnorm_stats(
        '{"input_i":"nan","input_tp":"-1","input_lra":"2","input_thresh":"-20"}'
    ) is None


def test_analyze_endpoint_rejects_empty_and_invalid_uploads():
    assert client.post("/api/analyze", files={"file": ("empty.wav", b"", "audio/wav")}).status_code == 400
    assert client.post("/api/analyze", files={"file": ("bad.bin", b"not audio", "application/octet-stream")}).status_code == 422


def test_analyze_endpoint_rejects_more_than_two_channels():
    response = client.post(
        "/api/analyze",
        files={"file": ("surround.wav", wav_bytes(make_tone(channels=3)), "audio/wav")},
    )
    assert response.status_code == 400
    assert "mono or stereo" in response.json()["detail"]


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg/FFprobe required")
def test_analyze_endpoint_returns_ebu_r128_measurements():
    amplitude = 10 ** (-23 / 20)
    time_axis = np.arange(48000 * 4) / 48000
    tone = (amplitude * np.sin(2 * np.pi * 997 * time_axis)).astype(np.float32)
    response = client.post(
        "/api/analyze",
        files={"file": ("tone.wav", wav_bytes(np.column_stack((tone, tone))), "audio/wav")},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert abs(result["integrated_lufs"] - (-23.0)) < 0.5
    assert abs(result["true_peak_dbtp"] - (-23.0)) < 0.5
    assert result["standard"].startswith("EBU R128")


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg/FFprobe required")
def test_aac_endpoint_round_trip_returns_aligned_wav():
    sample_rate = 48000
    samples = make_tone(sample_rate=sample_rate, duration=2)
    response = client.post(
        "/api/codec/aac128",
        data={"sample_rate": str(sample_rate), "channels": "2", "target_samples": str(len(samples))},
        files={"file": ("master.wav", wav_bytes(samples, sample_rate), "audio/wav")},
    )
    assert response.status_code == 200, response.text
    assert response.headers["x-codec"] == "AAC-LC 128 kbps"
    returned_rate, returned = wavfile.read(io.BytesIO(response.content))
    assert returned_rate == sample_rate
    assert returned.shape == samples.shape


def test_aac_endpoint_rejects_non_wav_container():
    response = client.post(
        "/api/codec/aac128",
        data={"sample_rate": "48000", "channels": "2", "target_samples": "96000"},
        files={"file": ("payload.bin", b"not a wav file", "application/octet-stream")},
    )
    assert response.status_code == 415


def test_aac_endpoint_rejects_duration_over_limit():
    response = client.post(
        "/api/codec/aac128",
        data={"sample_rate": "48000", "channels": "2", "target_samples": str(48000 * 60 * 21)},
        files={"file": ("master.wav", wav_bytes(make_tone()), "audio/wav")},
    )
    assert response.status_code == 400
    assert "duration" in response.json()["detail"]


def test_aac_endpoint_rejects_invalid_channel_metadata():
    response = client.post(
        "/api/codec/aac128",
        data={"sample_rate": "48000", "channels": "3", "target_samples": "96000"},
        files={"file": ("master.wav", wav_bytes(make_tone()), "audio/wav")},
    )
    assert response.status_code == 400
