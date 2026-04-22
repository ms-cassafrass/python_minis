from __future__ import annotations

import numpy as np
from scipy.signal import butter, buttord, filtfilt

from .models import ExclusionSettings, FilterSettings, Recording


def parse_stopband_frequencies(raw: str) -> list[float]:
    frequencies: list[float] = []
    for piece in raw.split(","):
        piece = piece.strip()
        if not piece:
            continue
        frequencies.append(float(piece))
    return frequencies


def _apply_filter_segment(segment: np.ndarray, b: np.ndarray, a: np.ndarray) -> np.ndarray:
    if segment.size <= 3 * max(len(a), len(b)):
        return segment
    return filtfilt(b, a, segment)


def _matlab_pulse_exclusion_indices(recording: Recording, settings: ExclusionSettings | None) -> np.ndarray | None:
    if settings is None:
        return None
    if not settings.enabled:
        return None
    starts: list[float] = []
    ends: list[float] = []
    for piece in settings.start_pulse_ms.split(","):
        value = piece.strip()
        if value and value != "...":
            starts.append(float(value))
    for piece in settings.end_pulse_ms.split(","):
        value = piece.strip()
        if value and value != "...":
            ends.append(float(value))
    pair_count = min(len(starts), len(ends))
    if pair_count == 0:
        return None
    excluded_times_ms = np.vstack((np.asarray(starts[:pair_count], dtype=float), np.asarray(ends[:pair_count], dtype=float)))
    return np.round(1000.0 * excluded_times_ms / recording.sample_interval_ms).astype(int) + 1


def filter_trace(
    recording: Recording,
    trace: np.ndarray,
    settings: FilterSettings,
    exclusion_settings: ExclusionSettings | None = None,
) -> np.ndarray:
    if not settings.enabled:
        return trace.copy()

    filtered = trace.astype(float).copy()
    sampling_hz = 1000.0 / recording.sample_interval_ms
    nyquist = sampling_hz / 2.0
    stopband_width = max(settings.bandwidth_hz, 0.1)
    sweep_duration = max(1, int(np.floor(filtered.size / max(1, recording.sweep_count))))
    pulse_exclusion_indices = _matlab_pulse_exclusion_indices(recording, exclusion_settings)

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
        order = min(max(1, int(order)), 2, max(1, int(settings.filter_order)))
        b, a = butter(order, wn, btype="bandstop")
        sweep_count = max(1, recording.sweep_count)
        for sweep in range(1, sweep_count + 1):
            sweep_start_1 = (sweep - 1) * sweep_duration + 1
            sweep_end_1 = min(filtered.size, sweep * sweep_duration)
            if pulse_exclusion_indices is None:
                filtered[sweep_start_1 - 1 : sweep_end_1] = _apply_filter_segment(
                    filtered[sweep_start_1 - 1 : sweep_end_1],
                    b,
                    a,
                )
                continue

            exclusion_parts = pulse_exclusion_indices.shape[1]
            for part in range(exclusion_parts + 1):
                if part == 0:
                    segment_start_1 = sweep_start_1
                    segment_end_1 = int(pulse_exclusion_indices[0, 0] - 1)
                elif part == exclusion_parts:
                    segment_start_1 = (sweep - 1) * sweep_duration + int(pulse_exclusion_indices[1, -1]) + 1
                    segment_end_1 = filtered.size
                else:
                    segment_start_1 = (sweep - 1) * sweep_duration + int(pulse_exclusion_indices[1, part - 1]) + 1
                    segment_end_1 = (sweep - 1) * sweep_duration + int(pulse_exclusion_indices[0, part])
                segment_start_1 = max(1, segment_start_1)
                segment_end_1 = min(filtered.size, segment_end_1)
                if segment_end_1 < segment_start_1:
                    continue
                filtered[segment_start_1 - 1 : segment_end_1] = _apply_filter_segment(
                    filtered[segment_start_1 - 1 : segment_end_1],
                    b,
                    a,
                )
    return filtered
