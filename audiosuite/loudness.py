"""ITU-R BS.1770-4 loudness measurement and normalization (pure Python).

Implements:
  * K-weighting: the two cascaded bi-quads (a +4 dB high shelf at 1.68 kHz
    followed by a 38 Hz high-pass), designed for any sample rate from the
    same analogue prototypes the reference implementations use.
  * 400 ms measurement blocks with 75 % overlap.
  * Absolute (-70 LUFS) and relative (-10 LU) gating.
  * A gain-based normalizer that hits the target and keeps peaks under a
    dBFS ceiling.  Loudness before and after is returned for the manifest.
"""

from __future__ import annotations

import math

ABS_GATE = -70.0
REL_GATE_DELTA = -10.0


def _high_shelf(fs, f0=1681.9744509555319, q=0.7071752369554193, gain_db=3.99984385397):
    k = math.tan(math.pi * f0 / fs)
    vh = 10.0 ** (gain_db / 20.0)
    vb = vh ** 0.4996667741545416
    a0 = 1.0 + k / q + k * k
    return (
        (vh + vb * k / q + k * k) / a0,
        2.0 * (k * k - vh) / a0,
        (vh - vb * k / q + k * k) / a0,
        2.0 * (k * k - 1.0) / a0,
        (1.0 - k / q + k * k) / a0,
    )


def _high_pass(fs, f0=38.13547087613982, q=0.5003270373238773):
    k = math.tan(math.pi * f0 / fs)
    a0 = 1.0 + k / q + k * k
    return (
        1.0 / a0,
        -2.0 / a0,
        1.0 / a0,
        2.0 * (k * k - 1.0) / a0,
        (1.0 - k / q + k * k) / a0,
    )


def _biquad(x, coeffs):
    b0, b1, b2, a1, a2 = coeffs
    y = [0.0] * len(x)
    x1 = x2 = y1 = y2 = 0.0
    for i in range(len(x)):
        xi = x[i]
        yi = b0 * xi + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2 = x1
        x1 = xi
        y2 = y1
        y1 = yi
        y[i] = yi
    return y


def k_weight(x, fs):
    """Apply BS.1770 K-weighting to a mono signal."""
    return _biquad(_biquad(x, _high_shelf(fs)), _high_pass(fs))


def integrated_loudness(samples, fs):
    """Gated integrated loudness in LUFS. Returns None for silence."""
    if not samples:
        return None
    y = k_weight(samples, fs)
    block = int(0.4 * fs)
    step = int(0.1 * fs)
    if len(y) < block:
        block = len(y)
        step = max(1, block // 4)
    if block <= 0:
        return None
    z = []
    for start in range(0, len(y) - block + 1, step):
        seg = y[start:start + block]
        ms = sum(v * v for v in seg) / len(seg)
        z.append(ms)
    if not z:
        return None
    loud = []
    for ms in z:
        if ms <= 0.0:
            loud.append(-math.inf)
        else:
            loud.append(-0.691 + 10.0 * math.log10(ms))
    abs_ok = [v for v in loud if v > ABS_GATE]
    if not abs_ok:
        return None
    mean_ok = sum(10 ** ((v + 0.691) / 10.0) for v in abs_ok) / len(abs_ok)
    rel_threshold = -0.691 + 10.0 * math.log10(mean_ok) + REL_GATE_DELTA
    final = [v for v in loud if v > ABS_GATE and v > rel_threshold]
    if not final:
        return None
    m = sum(10 ** ((v + 0.691) / 10.0) for v in final) / len(final)
    return -0.691 + 10.0 * math.log10(m)


def peak_dbfs(samples):
    peak = max((abs(v) for v in samples), default=0.0)
    if peak <= 0:
        return -math.inf
    return 20.0 * math.log10(peak)


def normalize(samples, fs, target_lufs=-14.0, ceiling_dbfs=-1.0, max_iter=4):
    """Gain-normalize to the target integrated loudness under a peak ceiling.

    Returns (samples_out, before_lufs, after_lufs, gain_db).  When the
    neutral gain would push peaks above the ceiling, a tanh soft limiter is
    applied and the gain is refined (the loop converges in 1-2 passes).
    """
    before = integrated_loudness(samples, fs)
    if before is None:
        return list(samples), None, None, 0.0
    ceiling = 10.0 ** (ceiling_dbfs / 20.0)
    target = float(target_lufs)
    cur = list(samples)
    after = before
    gain_db = 0.0
    for _ in range(max_iter):
        gain_db += target - after
        g = 10.0 ** (gain_db / 20.0)
        cur = [v * g for v in samples]
        peak = max((abs(v) for v in cur), default=0.0)
        if peak > ceiling:
            k = ceiling
            cur = [k * math.tanh(v / k) for v in cur]
        new_after = integrated_loudness(cur, fs)
        if new_after is None:
            break
        if new_after <= after + 0.01:
            # the limiter saturated: more gain cannot help, keep this result
            after = new_after
            break
        after = new_after
        if abs(after - target) < 0.05:
            break
    return cur, before, after, gain_db
