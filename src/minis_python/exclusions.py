from __future__ import annotations

import numpy as np

from .models import ExclusionSettings, Recording


def _parse_times_ms(raw: str) -> list[float]:
    times: list[float] = []
    text = raw.strip()
    if not text or text == "...":
        return times
    for piece in text.split(","):
        value = piece.strip()
        if not value or value == "...":
            continue
        times.append(float(value))
    return times


def exclusion_intervals_ms(settings: ExclusionSettings) -> list[tuple[float, float]]:
    if not settings.enabled:
        return []
    intervals: list[tuple[float, float]] = []
    pairs = (
        (_parse_times_ms(settings.start_pulse_ms), _parse_times_ms(settings.end_pulse_ms)),
        (_parse_times_ms(settings.start_glitch_ms), _parse_times_ms(settings.end_glitch_ms)),
    )
    for starts, ends in pairs:
        for start_ms, end_ms in zip(starts, ends):
            if end_ms <= start_ms:
                continue
            intervals.append((start_ms, end_ms))
    return intervals


def exclusion_mask(recording: Recording, settings: ExclusionSettings) -> np.ndarray:
    mask = np.zeros(recording.trace.size, dtype=bool)
    intervals = exclusion_intervals_ms(settings)
    if not intervals:
        return mask

    sweep_samples = recording.sweep_sample_count or recording.trace.size
    for sweep_index in range(max(1, recording.sweep_count)):
        sweep_offset = sweep_index * sweep_samples
        sweep_limit = min(recording.trace.size, sweep_offset + sweep_samples)
        for start_ms, end_ms in intervals:
            start_index = sweep_offset + max(0, int(round(start_ms / recording.sample_interval_ms)))
            end_index = sweep_offset + min(
                sweep_limit - sweep_offset,
                int(round(end_ms / recording.sample_interval_ms)),
            )
            if end_index <= start_index:
                continue
            mask[start_index:end_index] = True
    return mask


def expanded_detection_mask(recording: Recording, exclusion_settings: ExclusionSettings, search_radius_samples: int) -> np.ndarray:
    mask = exclusion_mask(recording, exclusion_settings)
    if search_radius_samples > 0 and np.any(mask):
        kernel = np.ones(1 + 2 * search_radius_samples, dtype=int)
        mask = np.convolve(mask.astype(int), kernel, mode="same") > 0
    return mask
