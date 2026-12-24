import numpy as np
from main import align_decoded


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
