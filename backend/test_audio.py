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
