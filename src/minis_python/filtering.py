from __future__ import annotations

import numpy as np
from scipy.signal import butter, buttord, filtfilt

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
        stop_lower = max(0.01, frequency_hz - stopband_width / 2.0)
        stop_upper = min(nyquist - 0.01, frequency_hz + stopband_width / 2.0)
        pass_lower = max(0.01, frequency_hz - 3.0)
        pass_upper = min(nyquist - 0.01, frequency_hz + 3.0)
        if not (pass_lower < stop_lower < stop_upper < pass_upper):
            continue
        wp = [pass_lower / nyquist, pass_upper / nyquist]
        ws = [stop_lower / nyquist, stop_upper / nyquist]
        order, wn = buttord(wp, ws, gpass=0.01, gstop=3.0)
        order = min(max(1, int(order)), max(1, int(settings.filter_order)))
        b, a = butter(order, wn, btype="bandstop")
        if (
            recording.sweep_count > 1
            and recording.sweep_sample_count
            and filtered.size == recording.sweep_count * recording.sweep_sample_count
        ):
            for sweep in range(recording.sweep_count):
                start = sweep * recording.sweep_sample_count
                end = start + recording.sweep_sample_count
                filtered[start:end] = filtfilt(b, a, filtered[start:end])
        else:
            filtered = filtfilt(b, a, filtered)
    return filtered
