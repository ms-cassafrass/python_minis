from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks

from .models import DetectionSettings, Event, Recording


def select_signal(recording: Recording, settings: DetectionSettings, trace_override: np.ndarray | None = None) -> np.ndarray:
    if trace_override is not None:
        trace = trace_override
    else:
        trace = recording.current if settings.voltage_clamp else recording.trace
    return -trace if settings.down_going else trace


def smooth_trace(trace: np.ndarray, sample_interval_ms: float, smooth_window_ms: float) -> np.ndarray:
    win = max(1, int(round(smooth_window_ms / sample_interval_ms)))
    data = trace.astype(float)
    if win <= 1 or data.size <= (2 * win + 1):
        return data.copy()

    offsets = np.arange(-(win - 1), win, dtype=float)
    gsd = win / 2.0
    weights = np.exp(-((offsets / gsd) ** 2))
    weights /= weights.sum()

    smoothed = np.convolve(data, weights, mode="same")
    smoothed[:win] = data[:win]
    smoothed[-(win + 1) :] = data[-(win + 1) :]
    return smoothed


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
    adjusted = segment.astype(float) - baseline_value
    if adjusted.size == 0 or peak_value - baseline_value <= 0:
        return 0, 0, max(0, segment.size - 1)

    if float(np.min(adjusted)) > 0.0:
        adjusted = adjusted - float(np.min(adjusted))

    def marker_index(fraction: float) -> int:
        target = fraction * adjusted[-1]
        difference = adjusted - target
        nonpositive = np.where(difference <= 0)[0]
        if nonpositive.size == 0:
            return 0
        start = int(nonpositive[-1])
        return start + int(np.argmin(np.abs(difference[start:])))

    low_idx = marker_index(low_fraction)
    mid_idx = marker_index(0.5)
    high_idx = marker_index(high_fraction)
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


def _measure_baseline(
    trace: np.ndarray,
    peak_index: int,
    search_start_index: int,
    baseline_samples: int,
    previous_peak_index: int | None,
    trough_offset_samples: int,
) -> tuple[int, int, float] | None:
    if search_start_index >= peak_index:
        return None

    segment = trace[search_start_index : peak_index + 1]
    if segment.size < 5:
        return None

    trough_index = search_start_index + int(np.argmin(segment))
    baseline_end_index = min(trough_index + trough_offset_samples, peak_index - 4)
    if baseline_end_index <= 0:
        return None

    lower_bound = 0 if previous_peak_index is None else previous_peak_index
    baseline_start_index = max(baseline_end_index - baseline_samples + 1, lower_bound)
    if baseline_start_index > baseline_end_index:
        return None

    baseline_window = trace[baseline_start_index : baseline_end_index + 1]
    if baseline_window.size == 0:
        return None
    return baseline_start_index, baseline_end_index, float(np.mean(baseline_window))


def _build_candidate_event(
    recording: Recording,
    settings: DetectionSettings,
    trace: np.ndarray,
    candidate_peaks: np.ndarray,
    all_peaks: np.ndarray,
    accepted_events: list[Event],
    peak_index: int,
    baseline_samples: int,
    max_search_samples: int,
) -> Event | None:
    previous_peak_index = accepted_events[-1].peak_index if accepted_events else None
    search_start = max(peak_index - max_search_samples + 1, int(0.5 * max_search_samples))
    if previous_peak_index is not None:
        search_start = max(search_start, previous_peak_index)

    trough_offset = int(round(0.2 * baseline_samples))
    baseline = _measure_baseline(
        trace,
        peak_index,
        search_start,
        baseline_samples,
        previous_peak_index,
        trough_offset,
    )
    if baseline is None:
        return None
    baseline_start, baseline_end, baseline_value = baseline

    local_segment = trace[search_start : peak_index + 1]
    trough_index = search_start + int(np.argmin(local_segment))
    intervening_peaks = all_peaks[(all_peaks >= trough_index) & (all_peaks < peak_index - 1)]
    if intervening_peaks.size and float(np.max(trace[intervening_peaks])) >= float(trace[peak_index]):
        return None

    event = _build_event(recording, settings, trace, trace, peak_index, baseline_end, baseline_start, baseline_value)
    if event is None:
        return _build_secondary_candidate(
            recording,
            settings,
            trace,
            accepted_events,
            peak_index,
            trough_index,
            search_start,
            max_search_samples,
            baseline_samples,
        )

    corrected = _correct_rise_shape(
        recording,
        settings,
        trace,
        candidate_peaks,
        accepted_events,
        event,
        baseline_samples,
    )
    if corrected is None:
        return None

    return _correct_baseline_distance(
        recording,
        settings,
        trace,
        accepted_events,
        corrected,
        baseline_samples,
    )


def _rise_shape_ratio(event: Event) -> float:
    first_half = event.rt_mid_index - event.rt_low_index
    second_half = event.rt_high_index - event.rt_mid_index
    if second_half <= 0:
        return float("inf")
    return first_half / second_half


def _correct_rise_shape(
    recording: Recording,
    settings: DetectionSettings,
    trace: np.ndarray,
    candidate_peaks: np.ndarray,
    accepted_events: list[Event],
    event: Event,
    baseline_samples: int,
) -> Event | None:
    ratio = _rise_shape_ratio(event)
    previous_peak_index = accepted_events[-1].peak_index if accepted_events else None

    if ratio >= 5.0:
        corrected = event
        for _ in range(2):
            next_peaks = candidate_peaks[candidate_peaks >= corrected.baseline_end_index]
            if next_peaks.size == 0 or int(next_peaks[0]) >= corrected.peak_index:
                break
            baseline = _measure_baseline(
                trace,
                corrected.peak_index,
                int(next_peaks[0]) + 1,
                baseline_samples,
                previous_peak_index,
                int(round(0.2 * baseline_samples)),
            )
            if baseline is None:
                return None
            baseline_start, baseline_end, baseline_value = baseline
            updated = _build_event(
                recording,
                settings,
                trace,
                trace,
                corrected.peak_index,
                baseline_end,
                baseline_start,
                baseline_value,
            )
            if updated is None:
                return None
            corrected = updated
            if _rise_shape_ratio(corrected) < 5.0:
                break
        return corrected

    if ratio <= 0.2:
        previous_candidates = candidate_peaks[candidate_peaks < event.peak_index]
        previous_candidates = previous_candidates[previous_candidates > event.baseline_end_index]
        if previous_candidates.size:
            shifted_peak = int(previous_candidates[-1])
            shifted = _build_event(
                recording,
                settings,
                trace,
                trace,
                shifted_peak,
                event.baseline_end_index,
                event.baseline_start_index,
                event.baseline_value,
            )
            if shifted is not None:
                return shifted

    return event


def _correct_baseline_distance(
    recording: Recording,
    settings: DetectionSettings,
    trace: np.ndarray,
    accepted_events: list[Event],
    event: Event,
    baseline_samples: int,
) -> Event | None:
    if settings.rt_interval_label == "20-80%":
        max_distance = baseline_samples
    else:
        max_distance = int(np.ceil(0.5 * baseline_samples))

    if event.rt_low_index - event.baseline_end_index <= max_distance:
        return event

    search_start = event.rt_low_index - int(np.ceil(0.5 * baseline_samples))
    if search_start < 0:
        return event

    previous_peak_index = accepted_events[-1].peak_index if accepted_events else None
    baseline = _measure_baseline(
        trace,
        event.peak_index,
        search_start,
        baseline_samples,
        previous_peak_index,
        int(round(0.2 * baseline_samples)),
    )
    if baseline is None:
        return None
    baseline_start, baseline_end, baseline_value = baseline
    return _build_event(recording, settings, trace, trace, event.peak_index, baseline_end, baseline_start, baseline_value)


def _build_secondary_candidate(
    recording: Recording,
    settings: DetectionSettings,
    trace: np.ndarray,
    accepted_events: list[Event],
    peak_index: int,
    trough_index: int,
    search_start: int,
    max_search_samples: int,
    baseline_samples: int,
) -> Event | None:
    if not accepted_events:
        return None
    previous_event = accepted_events[-1]
    amplitude = float(trace[peak_index] - trace[trough_index])
    if not (settings.amplitude_lower_bound < amplitude < settings.amplitude_upper_bound):
        return None
    if previous_event.peak_value <= float(trace[peak_index]):
        return None
    if peak_index - previous_event.peak_index > 3 * max_search_samples:
        return None

    trial_event = _build_event(
        recording,
        settings,
        trace,
        trace,
        peak_index,
        trough_index,
        max(search_start, trough_index - 1),
        float(trace[trough_index]),
    )
    if trial_event is None:
        return None
    ratio = _rise_shape_ratio(trial_event)
    if 0.3 < ratio < 2.5 and trial_event.rt_low_index - trough_index < baseline_samples:
        return trial_event
    return None


def detect_events(recording: Recording, settings: DetectionSettings, trace_override: np.ndarray | None = None) -> list[Event]:
    trace = trace_override if trace_override is not None else (recording.current if settings.voltage_clamp else recording.trace)
    working_trace = select_signal(recording, settings, trace_override=trace)
    smoothed = smooth_trace(working_trace, recording.sample_interval_ms, settings.smooth_window_ms)

    peaks, _ = find_peaks(smoothed)

    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    max_search_samples = max(1, int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    refractory_samples = max(1, int(np.ceil(settings.peak_integration_period_ms / recording.sample_interval_ms)))

    events: list[Event] = []
    for peak_index in peaks:
        future_peaks = peaks[(peaks > peak_index) & (peaks <= peak_index + refractory_samples)]
        if future_peaks.size and float(smoothed[peak_index]) <= float(np.max(smoothed[future_peaks])):
            continue
        if events and peak_index - events[-1].peak_index <= refractory_samples:
            continue

        event = _build_candidate_event(
            recording,
            settings,
            smoothed,
            peaks,
            peaks,
            events,
            peak_index=int(peak_index),
            baseline_samples=baseline_samples,
            max_search_samples=max_search_samples,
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


def add_event(
    recording: Recording,
    settings: DetectionSettings,
    events: list[Event],
    peak_index: int,
    trace_override: np.ndarray | None = None,
) -> list[Event]:
    start = max(0, peak_index - int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    end = min(recording.trace.size, peak_index + int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    if end - start < 3:
        return events

    trace = trace_override if trace_override is not None else (recording.current if settings.voltage_clamp else recording.trace)
    working_trace = select_signal(recording, settings, trace_override=trace)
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


def update_baseline(
    recording: Recording,
    settings: DetectionSettings,
    events: list[Event],
    event_index: int,
    baseline_index: int,
    trace_override: np.ndarray | None = None,
) -> list[Event]:
    if event_index < 0 or event_index >= len(events):
        return events
    event = events[event_index]
    if baseline_index >= event.peak_index:
        return events

    trace = trace_override if trace_override is not None else (recording.current if settings.voltage_clamp else recording.trace)
    working_trace = select_signal(recording, settings, trace_override=trace)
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
