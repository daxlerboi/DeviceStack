import numpy as np
from main import align_decoded, parse_loudnorm_stats


def test_alignment_removes_encoder_delay_and_preserves_length():
    rng = np.random.default_rng(7)
    reference = rng.normal(0, 0.1, (48000 * 3, 2)).astype(np.float32)
    delay = 1024
    decoded = np.vstack([np.zeros((delay, 2), np.float32), reference[:-delay]])
    aligned, lag = align_decoded(decoded, reference, 48000)
    assert lag == delay
    assert aligned.shape == reference.shape
    assert np.corrcoef(aligned[2000:-2000, 0], reference[2000:-2000, 0])[0, 1] > 0.999


def test_parse_loudnorm_stats_extracts_measurements():
    from main import parse_loudnorm_stats
    log = """ffmpeg banner
    {
      "input_i" : "-8.42",
      "input_tp" : "-0.31",
      "input_lra" : "4.20",
      "input_thresh" : "-18.50",
      "output_i" : "-23.00"
    }
    """
    result = parse_loudnorm_stats(log)
    assert result == {
        "input_i": -8.42,
        "input_tp": -0.31,
        "input_lra": 4.2,
        "input_thresh": -18.5,
    }


def test_parse_loudnorm_stats_rejects_missing_or_nonfinite_values():
    from main import parse_loudnorm_stats
    assert parse_loudnorm_stats('{"input_i":"-12"}') is None
    assert parse_loudnorm_stats('{"input_i":"nan","input_tp":"-1","input_lra":"2","input_thresh":"-20"}') is None


def test_ffmpeg_loudnorm_known_stereo_tone():
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    import pytest
    from scipy.io import wavfile

    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg is not installed")
    sample_rate = 48000
    duration = 4
    amplitude = 10 ** (-23 / 20)
    time = np.arange(sample_rate * duration) / sample_rate
    tone = (amplitude * np.sin(2 * np.pi * 997 * time)).astype(np.float32)
    stereo = np.column_stack((tone, tone))
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / "calibration.wav"
        wavfile.write(source, sample_rate, stereo)
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(source),
             "-map", "0:a:0", "-af",
             "loudnorm=I=-23:TP=-1:LRA=7:linear=false:print_format=json",
             "-f", "null", "-"],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    measured = parse_loudnorm_stats(result.stderr.decode("utf-8", errors="replace"))
    assert measured is not None
    assert abs(measured["input_i"] - (-23.0)) < 0.25
    assert abs(measured["input_tp"] - (-23.0)) < 0.25
