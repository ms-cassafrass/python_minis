from __future__ import annotations

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks

from .models import DetectionSettings, Event, Recording


def select_signal(recording: Recording, settings: DetectionSettings, trace_override: np.ndarray | None = None) -> np.ndarray:
    if trace_override is not None:
        trace = trace_override
    else:
        trace = recording.current if settings.voltage_clamp else recording.trace
    return -trace if settings.down_going else trace


def smooth_trace(trace: np.ndarray, sample_interval_ms: float, smooth_window_ms: float) -> np.ndarray:
    samples = max(1, int(round(smooth_window_ms / sample_interval_ms)))
    return uniform_filter1d(trace.astype(float), size=samples, mode="nearest")


def _calc_decay_ms(working_trace: np.ndarray, baseline_value: float, peak_index: int, sample_interval_ms: float) -> float:
    adjusted = working_trace - baseline_value
    peak_value = adjusted[peak_index]
    if peak_value <= 0:
        return float("nan")
    target = peak_value / np.e
    end_index = min(working_trace.size, peak_index + max(2, int(round(30.0 / sample_interval_ms))))
    post_peak = adjusted[peak_index:end_index]
    below = np.where(post_peak <= target)[0]
    if below.size == 0:
        return float("nan")
    return float(below[0] * sample_interval_ms)


def _rise_mark_indices(
    segment: np.ndarray,
    baseline_value: float,
    peak_value: float,
    low_fraction: float,
    high_fraction: float,
) -> tuple[int, int, int]:
    amplitude = peak_value - baseline_value
    if amplitude <= 0:
        return 0, 0, max(0, segment.size - 1)
    low_target = baseline_value + low_fraction * amplitude
    mid_target = baseline_value + 0.5 * amplitude
    high_target = baseline_value + high_fraction * amplitude
    low_idx = int(np.argmax(segment >= low_target))
    mid_idx = int(np.argmax(segment >= mid_target))
    high_idx = int(np.argmax(segment >= high_target))
    return low_idx, mid_idx, high_idx


def _build_event(
    recording: Recording,
    settings: DetectionSettings,
    raw_trace: np.ndarray,
    working_trace: np.ndarray,
    peak_index: int,
    baseline_end_index: int,
    baseline_start_index: int,
    baseline_value_working: float,
) -> Event | None:
    if baseline_end_index >= peak_index or baseline_start_index > baseline_end_index:
        return None

    peak_value_working = float(working_trace[peak_index])
    amplitude = peak_value_working - baseline_value_working
    if amplitude < settings.amplitude_lower_bound or amplitude > settings.amplitude_upper_bound:
        return None

    if settings.rt_interval_label == "20-80%":
        low_fraction, high_fraction = 0.2, 0.8
    else:
        low_fraction, high_fraction = 0.1, 0.9

    segment = working_trace[baseline_end_index : peak_index + 1]
    low_offset, mid_offset, high_offset = _rise_mark_indices(
        segment,
        baseline_value_working,
        peak_value_working,
        low_fraction,
        high_fraction,
    )
    rt_low_index = baseline_end_index + low_offset
    rt_mid_index = baseline_end_index + mid_offset
    rt_high_index = baseline_end_index + high_offset

    baseline_value_raw = float(raw_trace[baseline_end_index])
    return Event(
        peak_index=int(peak_index),
        peak_time_ms=float(peak_index * recording.sample_interval_ms),
        peak_value=float(raw_trace[peak_index]),
        baseline_start_index=int(baseline_start_index),
        baseline_start_time_ms=float(baseline_start_index * recording.sample_interval_ms),
        baseline_index=int(baseline_end_index),
        baseline_time_ms=float(baseline_end_index * recording.sample_interval_ms),
        baseline_end_index=int(baseline_end_index),
        baseline_end_time_ms=float(baseline_end_index * recording.sample_interval_ms),
        baseline_value=baseline_value_raw,
        amplitude=float(amplitude),
        rise_time_ms=float((peak_index - baseline_start_index + 1) * recording.sample_interval_ms),
        rt_interval_ms=float((rt_high_index - rt_low_index) * recording.sample_interval_ms),
        rt_low_time_ms=float(rt_low_index * recording.sample_interval_ms),
        rt_mid_time_ms=float(rt_mid_index * recording.sample_interval_ms),
        rt_high_time_ms=float(rt_high_index * recording.sample_interval_ms),
        rt_low_index=int(rt_low_index),
        rt_mid_index=int(rt_mid_index),
        rt_high_index=int(rt_high_index),
        rt_low_value=float(raw_trace[rt_low_index]),
        rt_mid_value=float(raw_trace[rt_mid_index]),
        rt_high_value=float(raw_trace[rt_high_index]),
        decay_ms=_calc_decay_ms(working_trace, baseline_value_working, peak_index, recording.sample_interval_ms),
        element_rise_length_samples=int(peak_index - baseline_start_index + 1),
        rt_interval_label=settings.rt_interval_label,
    )


def detect_events(recording: Recording, settings: DetectionSettings, trace_override: np.ndarray | None = None) -> list[Event]:
    trace = trace_override if trace_override is not None else (recording.current if settings.voltage_clamp else recording.trace)
    working_trace = select_signal(recording, settings, trace_override=trace)
    smoothed = smooth_trace(working_trace, recording.sample_interval_ms, settings.smooth_window_ms)

    min_distance = max(1, int(round(settings.peak_integration_period_ms / recording.sample_interval_ms)))
    peaks, _ = find_peaks(smoothed, distance=min_distance)

    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    max_search_samples = max(1, int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))

    events: list[Event] = []
    for peak_index in peaks:
        baseline_start = max(0, peak_index - max_search_samples)
        baseline_end = max(baseline_start + 1, peak_index - 1)
        if baseline_end <= baseline_start:
            continue

        baseline_window_start = max(baseline_start, baseline_end - baseline_samples + 1)
        local_segment = smoothed[baseline_start : baseline_end + 1]
        local_min_offset = int(np.argmin(local_segment))
        candidate_baseline_index = baseline_start + local_min_offset
        baseline_index = max(candidate_baseline_index, baseline_window_start)
        baseline_index = min(baseline_index, baseline_end)

        baseline_window = smoothed[baseline_index : baseline_end + 1]
        if baseline_window.size == 0:
            continue

        baseline_value = float(np.mean(baseline_window))
        event = _build_event(
            recording,
            settings,
            raw_trace=trace,
            working_trace=smoothed,
            peak_index=int(peak_index),
            baseline_end_index=int(baseline_index),
            baseline_start_index=int(baseline_window_start),
            baseline_value_working=baseline_value,
        )
        if event is None:
            continue
        events.append(event)

    return events


def nearest_event_index(events: list[Event], peak_index: int) -> int | None:
    if not events:
        return None
    distances = [abs(event.peak_index - peak_index) for event in events]
    return int(np.argmin(distances))


def delete_nearest_event(events: list[Event], peak_index: int) -> list[Event]:
    idx = nearest_event_index(events, peak_index)
    if idx is None:
        return events
    return [event for i, event in enumerate(events) if i != idx]


def add_event(recording: Recording, settings: DetectionSettings, events: list[Event], peak_index: int) -> list[Event]:
    start = max(0, peak_index - int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    end = min(recording.trace.size, peak_index + int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    if end - start < 3:
        return events

    trace = recording.current if settings.voltage_clamp else recording.trace
    working_trace = select_signal(recording, settings)
    local_segment = working_trace[start:end]
    local_peak_offset = int(np.argmax(local_segment))
    peak_index = start + local_peak_offset

    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    baseline_start = max(0, peak_index - baseline_samples)
    baseline_end = max(baseline_start + 1, peak_index - 1)
    baseline_window = working_trace[baseline_start : baseline_end + 1]
    if baseline_window.size == 0:
        return events

    local_min_offset = int(np.argmin(baseline_window))
    baseline_index = baseline_start + local_min_offset
    event = _build_event(
        recording,
        settings,
        raw_trace=trace,
        working_trace=working_trace,
        peak_index=int(peak_index),
        baseline_end_index=int(baseline_index),
        baseline_start_index=int(baseline_start),
        baseline_value_working=float(working_trace[baseline_index]),
    )
    if event is None:
        return events

    updated = events + [event]
    updated.sort(key=lambda event: event.peak_index)
    return updated


def update_baseline(recording: Recording, settings: DetectionSettings, events: list[Event], event_index: int, baseline_index: int) -> list[Event]:
    if event_index < 0 or event_index >= len(events):
        return events
    event = events[event_index]
    if baseline_index >= event.peak_index:
        return events

    trace = recording.current if settings.voltage_clamp else recording.trace
    working_trace = select_signal(recording, settings)
    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    baseline_start_index = max(0, baseline_index - baseline_samples + 1)
    updated_event = _build_event(
        recording,
        settings,
        raw_trace=trace,
        working_trace=working_trace,
        peak_index=event.peak_index,
        baseline_end_index=int(baseline_index),
        baseline_start_index=int(baseline_start_index),
        baseline_value_working=float(working_trace[baseline_index]),
    )
    if updated_event is None:
        return events
    updated_events = events.copy()
    updated_events[event_index] = updated_event
    return updated_events


def detect_smoothed_trace(recording: Recording, settings: DetectionSettings, trace_override: np.ndarray | None = None) -> np.ndarray:
    return smooth_trace(select_signal(recording, settings, trace_override=trace_override), recording.sample_interval_ms, settings.smooth_window_ms)
