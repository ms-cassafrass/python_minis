from __future__ import annotations

import numpy as np
from scipy.signal import butter, filtfilt

from .models import FilterSettings, Recording


def parse_stopband_frequencies(raw: str) -> list[float]:
    frequencies: list[float] = []
    for piece in raw.split(","):
        piece = piece.strip()
        if not piece:
            continue
        frequencies.append(float(piece))
    return frequencies


def filter_trace(recording: Recording, trace: np.ndarray, settings: FilterSettings) -> np.ndarray:
    if not settings.enabled:
        return trace.copy()

    filtered = trace.astype(float).copy()
    sampling_hz = 1000.0 / recording.sample_interval_ms
    nyquist = sampling_hz / 2.0
    stopband_width = max(settings.bandwidth_hz, 0.1)

    for frequency_hz in parse_stopband_frequencies(settings.stopband_frequencies_hz):
        lower = max(0.01, frequency_hz - stopband_width / 2.0)
        upper = min(nyquist - 0.01, frequency_hz + stopband_width / 2.0)
        if lower >= upper:
            continue
        wn = [lower / nyquist, upper / nyquist]
        b, a = butter(max(1, int(settings.filter_order)), wn, btype="bandstop")
        filtered = filtfilt(b, a, filtered)
    return filtered
