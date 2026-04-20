from __future__ import annotations

import numpy as np

from .exclusions import expanded_detection_mask
from .models import DetectionSettings, Event, ExclusionSettings, Recording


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
    gsd = win / 2.0
    filtfunc = np.zeros(max(1, 2 * win - 1), dtype=float)
    center = win - 1
    for offset in range(1, win):
        value = float(np.exp(-((offset / gsd) ** 2)))
        filtfunc[center - offset] = value
        filtfunc[center + offset] = value
    filtfunc[center] = 1.0
    filtfunc /= np.sum(filtfunc)
    lrmv = filtfunc.size - 1
    cdat = np.convolve(data, filtfunc, mode="full")
    start = int(round(lrmv / 2.0))
    end = cdat.size - int(round(lrmv / 2.0))
    cdat = cdat[start:end]
    if cdat.size > data.size:
        cdat = cdat[: data.size]
    cdat[:win] = data[:win]
    cdat[-(win + 1) :] = data[-(win + 1) :]
    return cdat


def _matlab_like_find_peaks(trace: np.ndarray) -> np.ndarray:
    if trace.size < 3:
        return np.asarray([], dtype=int)
    peaks: list[int] = []
    index = 1
    while index < trace.size - 1:
        left = float(trace[index - 1])
        center = float(trace[index])
        right = float(trace[index + 1])
        if center > left and center > right:
            peaks.append(index)
            index += 1
            continue
        if center > left and center == right:
            plateau_end = index + 1
            while plateau_end + 1 < trace.size and float(trace[plateau_end]) == float(trace[plateau_end + 1]):
                plateau_end += 1
            if float(trace[plateau_end]) > float(trace[plateau_end + 1]):
                peaks.append(index)
            index = plateau_end + 1
            continue
        index += 1
    return np.asarray(peaks, dtype=int)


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
    low_fraction: float,
    high_fraction: float,
) -> tuple[int, int, int]:
    adjusted = segment.astype(float) - baseline_value
    if adjusted.size == 0 or adjusted[-1] <= 0:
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

    return marker_index(low_fraction), marker_index(0.5), marker_index(high_fraction)


def _build_event(
    recording: Recording,
    settings: DetectionSettings,
    working_trace: np.ndarray,
    peak_index: int,
    baseline_end_index: int,
    baseline_start_index: int,
    baseline_value: float,
) -> Event | None:
    if baseline_end_index >= peak_index or baseline_start_index > baseline_end_index:
        return None

    peak_value = float(working_trace[peak_index])
    amplitude = peak_value - baseline_value
    if amplitude < settings.amplitude_lower_bound or amplitude > settings.amplitude_upper_bound:
        return None

    if settings.rt_interval_label == "20-80%":
        low_fraction, high_fraction = 0.2, 0.8
    else:
        low_fraction, high_fraction = 0.1, 0.9

    segment = working_trace[baseline_end_index : peak_index + 1]
    low_offset, mid_offset, high_offset = _rise_mark_indices(
        segment,
        baseline_value,
        low_fraction,
        high_fraction,
    )
    rt_low_index = baseline_end_index + low_offset
    rt_mid_index = baseline_end_index + mid_offset
    rt_high_index = baseline_end_index + high_offset

    return Event(
        peak_index=int(peak_index),
        peak_time_ms=float(peak_index * recording.sample_interval_ms),
        peak_value=peak_value,
        baseline_start_index=int(baseline_start_index),
        baseline_start_time_ms=float(baseline_start_index * recording.sample_interval_ms),
        baseline_index=int(baseline_end_index),
        baseline_time_ms=float(baseline_end_index * recording.sample_interval_ms),
        baseline_end_index=int(baseline_end_index),
        baseline_end_time_ms=float(baseline_end_index * recording.sample_interval_ms),
        baseline_value=float(baseline_value),
        amplitude=float(amplitude),
        rise_time_ms=float((peak_index - baseline_start_index + 1) * recording.sample_interval_ms),
        rt_interval_ms=float((rt_high_index - rt_low_index) * recording.sample_interval_ms),
        rt_low_time_ms=float(rt_low_index * recording.sample_interval_ms),
        rt_mid_time_ms=float(rt_mid_index * recording.sample_interval_ms),
        rt_high_time_ms=float(rt_high_index * recording.sample_interval_ms),
        rt_low_index=int(rt_low_index),
        rt_mid_index=int(rt_mid_index),
        rt_high_index=int(rt_high_index),
        rt_low_value=float(working_trace[rt_low_index]),
        rt_mid_value=float(working_trace[rt_mid_index]),
        rt_high_value=float(working_trace[rt_high_index]),
        decay_ms=_calc_decay_ms(working_trace, baseline_value, peak_index, recording.sample_interval_ms),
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


def _rise_shape_ratio(event: Event) -> float:
    first_half = event.rt_mid_index - event.rt_low_index
    second_half = event.rt_high_index - event.rt_mid_index
    if second_half <= 0:
        return float("inf")
    return first_half / second_half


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


def calc_rt_exact(
    segment: np.ndarray,
    baseline_value: float,
    rt_interval_label: str,
    sample_interval_ms: float,
) -> tuple[float, float, int, float, int, float, int]:
    if rt_interval_label == "20-80%":
        weights = (0.8, 0.5, 0.2)
    else:
        weights = (0.9, 0.5, 0.1)

    values = segment.astype(float) - baseline_value
    if values.size == 0:
        return 0.0, 1, 1, 1
    if float(np.min(values)) > 0.0:
        values = values - float(np.min(values))

    def marker_index(weight: float) -> int:
        shifted = values - weight * values[-1]
        original = shifted.copy()
        shifted[shifted > 0] = 0
        negative_positions = np.flatnonzero(shifted)
        if negative_positions.size == 0:
            return 1
        last_negative = int(negative_positions[-1])
        tail = original[last_negative:]
        reverse_index = int(np.argmin(np.abs(tail[::-1])))
        return values.size - reverse_index

    i90 = marker_index(weights[0])
    i50 = marker_index(weights[1])
    i10 = marker_index(weights[2])
    t10 = float((i10 - 1) * sample_interval_ms)
    t50 = float((i50 - 1) * sample_interval_ms)
    t90 = float((i90 - 1) * sample_interval_ms)
    return t90 - t10, t10, i10, t50, i50, t90, i90


def _create_event_from_matlab_state(
    recording: Recording,
    settings: DetectionSettings,
    trace: np.ndarray,
    peak_index_1: int,
    peak_time_ms: float,
    amplitude: float,
    baseline_value: float,
    baseline_start_1: int,
    baseline_end_1: int,
    t1090: float,
    t10: float,
    i10: int,
    t50: float,
    i50: int,
    t90: float,
    i90: int,
) -> Event:
    peak_index = peak_index_1 - 1
    baseline_start = baseline_start_1 - 1
    baseline_end = baseline_end_1 - 1
    rt_low_index = baseline_end + i10
    rt_mid_index = baseline_end + i50
    rt_high_index = baseline_end + i90
    return Event(
        peak_index=peak_index,
        peak_time_ms=peak_time_ms,
        peak_value=float(trace[peak_index]),
        baseline_start_index=baseline_start,
        baseline_start_time_ms=float((baseline_start_1 - 1) * recording.sample_interval_ms),
        baseline_index=baseline_end,
        baseline_time_ms=float((baseline_end_1 - 1) * recording.sample_interval_ms),
        baseline_end_index=baseline_end,
        baseline_end_time_ms=float((baseline_end_1 - 1) * recording.sample_interval_ms),
        baseline_value=float(baseline_value),
        amplitude=float(amplitude),
        rise_time_ms=float((peak_index_1 - baseline_start_1 + 1) * recording.sample_interval_ms),
        rt_interval_ms=float(t1090),
        rt_low_time_ms=float((baseline_end_1 - 1) * recording.sample_interval_ms + t10),
        rt_mid_time_ms=float((baseline_end_1 - 1) * recording.sample_interval_ms + t50),
        rt_high_time_ms=float((baseline_end_1 - 1) * recording.sample_interval_ms + t90),
        rt_low_index=int(rt_low_index),
        rt_mid_index=int(rt_mid_index),
        rt_high_index=int(rt_high_index),
        rt_low_value=float(trace[rt_low_index]),
        rt_mid_value=float(trace[rt_mid_index]),
        rt_high_value=float(trace[rt_high_index]),
        decay_ms=_calc_decay_ms(trace, baseline_value, peak_index, recording.sample_interval_ms),
        element_rise_length_samples=int(peak_index_1 - baseline_start_1 + 1),
        rt_interval_label=settings.rt_interval_label,
    )


def _correct_bl_exact(
    trace: np.ndarray,
    peak_index_1: int,
    new_sw_start_1: int,
    baseline_samples: int,
    settings: DetectionSettings,
    finalised_peak_indices_1: list[int],
) -> tuple[bool, float, float, int, int, int, int, int]:
    i_sw_start = new_sw_start_1 + 1
    segment = trace[i_sw_start - 1 : peak_index_1]
    if segment.size == 0:
        return False, 0.0, 0.0, 0, 0, 1, 1, 1
    i_trough = int(np.argmin(segment)) + 1
    i_trial_bl_end = min(i_sw_start - 1 + i_trough + int(round(0.2 * baseline_samples)), peak_index_1 - 4)
    if finalised_peak_indices_1:
        i_trial_bl_start = max(i_trial_bl_end - baseline_samples + 1, finalised_peak_indices_1[-1])
    else:
        i_trial_bl_start = i_trial_bl_end - baseline_samples + 1
    if i_trial_bl_start < 1 or i_trial_bl_end <= i_trial_bl_start:
        return False, 0.0, 0.0, 0, 0, 1, 1, 1
    trial_bl = float(np.mean(trace[i_trial_bl_start - 1 : i_trial_bl_end]))
    amp = float(trace[peak_index_1 - 1] - trial_bl)
    if not (settings.amplitude_lower_bound < amp < settings.amplitude_upper_bound):
        return False, amp, trial_bl, i_trial_bl_start, i_trial_bl_end, 1, 1, 1
    _, _, i10, _, i50, _, i90 = calc_rt_exact(
        trace[i_trial_bl_end - 1 : peak_index_1],
        trial_bl,
        settings.rt_interval_label,
        1.0,
    )
    return True, amp, trial_bl, i_trial_bl_start, i_trial_bl_end, i10, i50, i90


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
    max_distance = baseline_samples if settings.rt_interval_label == "20-80%" else int(np.ceil(0.5 * baseline_samples))
    if event.rt_low_index - event.baseline_end_index <= max_distance:
        return event

    search_start = event.rt_low_index - int(np.ceil(0.75 * baseline_samples))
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
    return _build_event(recording, settings, trace, event.peak_index, baseline_end, baseline_start, baseline_value)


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
    search_start = max(peak_index - max_search_samples + 1, int(round(0.5 * max_search_samples)))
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

    event = _build_event(recording, settings, trace, peak_index, baseline_end, baseline_start, baseline_value)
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
    return _correct_baseline_distance(recording, settings, trace, accepted_events, corrected, baseline_samples)


def detect_events(
    recording: Recording,
    settings: DetectionSettings,
    exclusion_settings: ExclusionSettings,
    trace_override: np.ndarray | None = None,
    decision_trace: list[dict[str, object]] | None = None,
    decision_trace_limit: int | None = None,
) -> list[Event]:
    trace = trace_override if trace_override is not None else (recording.current if settings.voltage_clamp else recording.trace)
    working_trace = select_signal(recording, settings, trace_override=trace)
    smoothed = smooth_trace(working_trace, recording.sample_interval_ms, settings.smooth_window_ms)
    peak_indices_zero = _matlab_like_find_peaks(smoothed)
    original_peak_indices_zero = peak_indices_zero.copy()
    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    max_search_samples = max(1, int(np.floor(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    refractory_samples = max(1, int(np.ceil(settings.peak_integration_period_ms / recording.sample_interval_ms)))
    exclusion_radius = max_search_samples + baseline_samples
    excluded = expanded_detection_mask(recording, exclusion_settings, exclusion_radius)
    excluded[: max(0, max_search_samples + refractory_samples - 1)] = True
    peak_indices_zero = peak_indices_zero[~excluded[peak_indices_zero]]
    peak_indices_1 = peak_indices_zero + 1

    dt = recording.sample_interval_ms
    events: list[Event] = []
    finalised_peak_indices_1: list[int] = []
    finalised_peak_times_ms: list[float] = []
    finalised_peak_values: list[float] = []

    for peak_index_1 in peak_indices_1:
        peak_index = peak_index_1 - 1
        peak_time_ms = float((peak_index_1 - 1) * dt)
        debug_row: dict[str, object] | None = None
        if decision_trace is not None and (decision_trace_limit is None or len(decision_trace) < decision_trace_limit):
            debug_row = {
                "candidate_peak_index": int(peak_index),
                "candidate_peak_time_ms": peak_time_ms,
                "candidate_peak_value": float(smoothed[peak_index]),
                "accepted_peaks_before": [int(index - 1) for index in finalised_peak_indices_1],
            }

        future_mask = (peak_indices_1 > peak_index_1) & (peak_indices_1 <= peak_index_1 + refractory_samples)
        refractory_peak_indices_1 = peak_indices_1[future_mask]
        refractory_peaks = smoothed[refractory_peak_indices_1 - 1]
        max_refractory_peak = float(np.max(refractory_peaks)) if refractory_peaks.size else None
        if debug_row is not None:
            debug_row["max_refractory_peak"] = max_refractory_peak
        if max_refractory_peak is not None and float(smoothed[peak_index]) <= max_refractory_peak:
            if debug_row is not None:
                debug_row["decision"] = "reject"
                debug_row["reason"] = "refractory_future_higher_or_equal"
                decision_trace.append(debug_row)
            continue

        if finalised_peak_times_ms and peak_time_ms - finalised_peak_times_ms[-1] <= settings.peak_integration_period_ms:
            if debug_row is not None:
                debug_row["decision"] = "reject"
                debug_row["reason"] = "refractory_behind_finalised_peak"
                decision_trace.append(debug_row)
            continue

        if finalised_peak_indices_1:
            i_sw_start = max(peak_index_1 - max_search_samples + 1, finalised_peak_indices_1[-1])
        else:
            i_sw_start = max(peak_index_1 - max_search_samples + 1, int(round(0.5 * max_search_samples)))
        if debug_row is not None:
            debug_row["i_sw_start"] = int(i_sw_start - 1)

        segment = smoothed[i_sw_start - 1 : peak_index_1]
        if segment.size == 0:
            if debug_row is not None:
                debug_row["decision"] = "reject"
                debug_row["reason"] = "empty_segment"
                decision_trace.append(debug_row)
            continue
        i_trough = int(np.argmin(segment)) + 1
        trough = float(np.min(segment))
        i_trial_bl_end = min(i_sw_start - 1 + i_trough + int(round(0.2 * baseline_samples)), peak_index_1 - 4)
        if finalised_peak_indices_1:
            i_trial_bl_start = max(i_trial_bl_end - baseline_samples + 1, finalised_peak_indices_1[-1])
        else:
            i_trial_bl_start = i_trial_bl_end - baseline_samples + 1
        if i_trial_bl_start < 1 or i_trial_bl_end <= i_trial_bl_start:
            if debug_row is not None:
                debug_row["i_trough"] = int(i_sw_start - 1 + i_trough - 1)
                debug_row["trial_bl_start"] = int(i_trial_bl_start - 1)
                debug_row["trial_bl_end"] = int(i_trial_bl_end - 1)
                debug_row["decision"] = "reject"
                debug_row["reason"] = "invalid_trial_baseline"
                decision_trace.append(debug_row)
            continue
        trial_bl = float(np.mean(smoothed[i_trial_bl_start - 1 : i_trial_bl_end]))
        if debug_row is not None:
            debug_row["i_trough"] = int(i_sw_start - 1 + i_trough - 1)
            debug_row["trough_value"] = trough
            debug_row["trial_bl_start"] = int(i_trial_bl_start - 1)
            debug_row["trial_bl_end"] = int(i_trial_bl_end - 1)
            debug_row["trial_bl"] = trial_bl

        original_peak_indices_1 = original_peak_indices_zero + 1
        between_mask = (original_peak_indices_1 >= i_sw_start - 1 + i_trough) & (original_peak_indices_1 < peak_index_1 - 1)
        between_peaks_1 = original_peak_indices_1[between_mask]
        higher_intervening = between_peaks_1.size and float(np.max(smoothed[between_peaks_1 - 1])) >= float(smoothed[peak_index])
        if debug_row is not None:
            debug_row["intervening_peak_indices"] = [int(index - 1) for index in between_peaks_1.tolist()]
            debug_row["higher_intervening"] = bool(higher_intervening)

        if not higher_intervening:
            amp = float(smoothed[peak_index] - trial_bl)
            if debug_row is not None:
                debug_row["amp"] = amp
            if settings.amplitude_lower_bound < amp < settings.amplitude_upper_bound:
                t1090, t10, i10, t50, i50, t90, i90 = calc_rt_exact(
                    smoothed[i_trial_bl_end - 1 : peak_index_1],
                    trial_bl,
                    settings.rt_interval_label,
                    dt,
                )
                part1_rt = i50 - i10
                part2_rt = i90 - i50
                ratio = float("inf") if part2_rt <= 0 else part1_rt / part2_rt
                if debug_row is not None:
                    debug_row["calc_rt_indices"] = {
                        "i10": int(i_trial_bl_end - 1 + i10 - 1),
                        "i50": int(i_trial_bl_end - 1 + i50 - 1),
                        "i90": int(i_trial_bl_end - 1 + i90 - 1),
                    }
                    debug_row["part1_rt"] = int(part1_rt)
                    debug_row["part2_rt"] = int(part2_rt)
                    debug_row["rise_ratio"] = ratio

                if ratio >= 5.0:
                    new_candidates = peak_indices_1[peak_indices_1 >= i_trial_bl_end]
                    if new_candidates.size:
                        new_sw_start = int(new_candidates[0])
                        if debug_row is not None:
                            debug_row["correct_bl_first_candidate"] = int(new_sw_start - 1)
                        if new_sw_start < peak_index_1:
                            pass_flag, amp, trial_bl, i_trial_bl_start, i_trial_bl_end, i10, i50, i90 = _correct_bl_exact(
                                smoothed,
                                peak_index_1,
                                new_sw_start,
                                baseline_samples,
                                settings,
                                finalised_peak_indices_1,
                            )
                            if debug_row is not None:
                                debug_row["correct_bl_first_pass"] = bool(pass_flag)
                                debug_row["correct_bl_first_amp"] = amp
                                debug_row["correct_bl_first_trial_bl"] = trial_bl
                                debug_row["correct_bl_first_trial_bl_start"] = int(i_trial_bl_start - 1)
                                debug_row["correct_bl_first_trial_bl_end"] = int(i_trial_bl_end - 1)
                                debug_row["correct_bl_first_indices"] = {
                                    "i10": int(i_trial_bl_end - 1 + i10 - 1),
                                    "i50": int(i_trial_bl_end - 1 + i50 - 1),
                                    "i90": int(i_trial_bl_end - 1 + i90 - 1),
                                }
                            if not pass_flag:
                                if debug_row is not None:
                                    debug_row["decision"] = "reject"
                                    debug_row["reason"] = "correct_bl_first_failed"
                                    decision_trace.append(debug_row)
                                continue
                            part1_rt = i50 - i10
                            part2_rt = i90 - i50
                            ratio = float("inf") if part2_rt <= 0 else part1_rt / part2_rt
                            if debug_row is not None:
                                debug_row["rise_ratio_after_first_correct_bl"] = ratio
                            if ratio >= 5.0:
                                new_candidates = peak_indices_1[peak_indices_1 >= i_trial_bl_end]
                                if new_candidates.size:
                                    new_sw_start = int(new_candidates[0])
                                    if debug_row is not None:
                                        debug_row["correct_bl_second_candidate"] = int(new_sw_start - 1)
                                    if new_sw_start != peak_index_1:
                                        pass_flag, amp, trial_bl, i_trial_bl_start, i_trial_bl_end, i10, i50, i90 = _correct_bl_exact(
                                            smoothed,
                                            peak_index_1,
                                            new_sw_start,
                                            baseline_samples,
                                            settings,
                                            finalised_peak_indices_1,
                                        )
                                        if debug_row is not None:
                                            debug_row["correct_bl_second_pass"] = bool(pass_flag)
                                            debug_row["correct_bl_second_amp"] = amp
                                            debug_row["correct_bl_second_trial_bl"] = trial_bl
                                            debug_row["correct_bl_second_trial_bl_start"] = int(i_trial_bl_start - 1)
                                            debug_row["correct_bl_second_trial_bl_end"] = int(i_trial_bl_end - 1)
                                            debug_row["correct_bl_second_indices"] = {
                                                "i10": int(i_trial_bl_end - 1 + i10 - 1),
                                                "i50": int(i_trial_bl_end - 1 + i50 - 1),
                                                "i90": int(i_trial_bl_end - 1 + i90 - 1),
                                            }
                                    if not pass_flag:
                                        if debug_row is not None:
                                            debug_row["decision"] = "reject"
                                            debug_row["reason"] = "correct_bl_second_failed"
                                            decision_trace.append(debug_row)
                                        continue

                elif ratio <= 0.2:
                    previous_candidates = peak_indices_1[peak_indices_1 < peak_index_1]
                    if previous_candidates.size:
                        new_peak_index_1 = int(previous_candidates[-1])
                        if debug_row is not None:
                            debug_row["shifted_peak_candidate"] = int(new_peak_index_1 - 1)
                        if new_peak_index_1 > i_trial_bl_end:
                            new_amp = float(smoothed[new_peak_index_1 - 1] - trial_bl)
                            if debug_row is not None:
                                debug_row["shifted_peak_amp"] = new_amp
                            if settings.amplitude_lower_bound < new_amp < settings.amplitude_upper_bound:
                                peak_index_1 = new_peak_index_1
                                peak_index = peak_index_1 - 1
                                peak_time_ms = float((peak_index_1 - 1) * dt)
                                amp = new_amp
                                t1090, t10, i10, t50, i50, t90, i90 = calc_rt_exact(
                                    smoothed[i_trial_bl_end - 1 : peak_index_1],
                                    trial_bl,
                                    settings.rt_interval_label,
                                    dt,
                                )
                                if debug_row is not None:
                                    debug_row["shifted_peak_accepted"] = True
                                    debug_row["candidate_peak_index_after_shift"] = int(peak_index)
                                    debug_row["candidate_peak_time_ms_after_shift"] = peak_time_ms

                baseline_offset = i_trial_bl_start - 1 + i10 - i_trial_bl_end
                baseline_too_far = (
                    settings.rt_interval_label == "10-90%" and baseline_offset > int(np.ceil(0.5 * baseline_samples))
                ) or (
                    settings.rt_interval_label == "20-80%" and baseline_offset > baseline_samples
                )
                if debug_row is not None:
                    debug_row["baseline_offset"] = int(baseline_offset)
                    debug_row["baseline_too_far"] = bool(baseline_too_far)
                if baseline_too_far:
                    i_sw_start = i_trial_bl_start - 1 + i10 - int(np.ceil(0.5 * baseline_samples))
                    i_sw_start = max(1, i_sw_start)
                    segment = smoothed[i_sw_start - 1 : peak_index_1]
                    if segment.size == 0:
                        if debug_row is not None:
                            debug_row["decision"] = "reject"
                            debug_row["reason"] = "empty_segment_after_baseline_correction"
                            decision_trace.append(debug_row)
                        continue
                    i_trough = int(np.argmin(segment)) + 1
                    i_trial_bl_end = min(i_sw_start - 1 + i_trough + int(round(0.2 * baseline_samples)), peak_index_1 - 4)
                    i_trial_bl_start = i_trial_bl_end - baseline_samples + 1
                    if i_trial_bl_start < 1 or i_trial_bl_end <= i_trial_bl_start:
                        if debug_row is not None:
                            debug_row["decision"] = "reject"
                            debug_row["reason"] = "invalid_baseline_after_baseline_correction"
                            decision_trace.append(debug_row)
                        continue
                    trial_bl = float(np.mean(smoothed[i_trial_bl_start - 1 : i_trial_bl_end]))
                    amp = float(smoothed[peak_index_1 - 1] - trial_bl)
                    if debug_row is not None:
                        debug_row["baseline_correction_i_sw_start"] = int(i_sw_start - 1)
                        debug_row["baseline_correction_i_trough"] = int(i_sw_start - 1 + i_trough - 1)
                        debug_row["baseline_correction_trial_bl_start"] = int(i_trial_bl_start - 1)
                        debug_row["baseline_correction_trial_bl_end"] = int(i_trial_bl_end - 1)
                        debug_row["baseline_correction_trial_bl"] = trial_bl
                        debug_row["baseline_correction_amp"] = amp
                    if settings.amplitude_lower_bound < amp < settings.amplitude_upper_bound:
                        t1090, t10, i10, t50, i50, t90, i90 = calc_rt_exact(
                            smoothed[i_trial_bl_end - 1 : peak_index_1],
                            trial_bl,
                            settings.rt_interval_label,
                            dt,
                        )
                        event = _create_event_from_matlab_state(
                            recording,
                            settings,
                            smoothed,
                            peak_index_1,
                            peak_time_ms,
                            amp,
                            trial_bl,
                            i_trial_bl_start,
                            i_trial_bl_end,
                            t1090,
                            t10,
                            i10,
                            t50,
                            i50,
                            t90,
                            i90,
                        )
                        events.append(event)
                        finalised_peak_indices_1.append(peak_index_1)
                        finalised_peak_times_ms.append(peak_time_ms)
                        finalised_peak_values.append(float(smoothed[peak_index_1 - 1]))
                        if debug_row is not None:
                            debug_row["decision"] = "accept"
                            debug_row["reason"] = "accept_after_baseline_correction"
                            debug_row["accepted_peak_index"] = int(peak_index_1 - 1)
                            debug_row["accepted_amplitude"] = amp
                            decision_trace.append(debug_row)
                    continue

                event = _create_event_from_matlab_state(
                    recording,
                    settings,
                    smoothed,
                    peak_index_1,
                    peak_time_ms,
                    amp,
                    trial_bl,
                    i_trial_bl_start,
                    i_trial_bl_end,
                    t1090,
                    t10,
                    i10,
                    t50,
                    i50,
                    t90,
                    i90,
                )
                events.append(event)
                finalised_peak_indices_1.append(peak_index_1)
                finalised_peak_times_ms.append(peak_time_ms)
                finalised_peak_values.append(float(smoothed[peak_index_1 - 1]))
                if debug_row is not None:
                    debug_row["decision"] = "accept"
                    debug_row["reason"] = "primary_accept"
                    debug_row["accepted_peak_index"] = int(peak_index_1 - 1)
                    debug_row["accepted_amplitude"] = amp
                    decision_trace.append(debug_row)
            else:
                amp_full = float(smoothed[peak_index] - trough)
                if debug_row is not None:
                    debug_row["amp_full"] = amp_full
                if (
                    finalised_peak_indices_1
                    and settings.amplitude_lower_bound < amp_full < settings.amplitude_upper_bound
                    and finalised_peak_values[-1] > float(smoothed[peak_index])
                    and peak_index_1 - finalised_peak_indices_1[-1] <= 3 * max_search_samples
                ):
                    t1090, t10, i10, t50, i50, t90, i90 = calc_rt_exact(
                        smoothed[i_sw_start - 1 + i_trough - 1 : peak_index_1],
                        trough,
                        settings.rt_interval_label,
                        dt,
                    )
                    part1_rt = i50 - i10
                    part2_rt = i90 - i50
                    ratio = float("inf") if part2_rt <= 0 else part1_rt / part2_rt
                    if debug_row is not None:
                        debug_row["secondary_rise_ratio"] = ratio
                        debug_row["secondary_i10"] = int(i_sw_start - 1 + i_trough - 1 + i10 - 1)
                    if 0.3 < ratio < 2.5 and i10 < baseline_samples:
                        baseline_center_1 = i_sw_start - 1 + i_trough
                        baseline_start_1 = baseline_center_1 - 1
                        baseline_end_1 = baseline_center_1 + 1
                        event = _create_event_from_matlab_state(
                            recording,
                            settings,
                            smoothed,
                            peak_index_1,
                            peak_time_ms,
                            amp_full,
                            trough,
                            baseline_start_1,
                            baseline_end_1,
                            t1090,
                            t10,
                            i10,
                            t50,
                            i50,
                            t90,
                            i90,
                        )
                        event.element_rise_length_samples = int(peak_index_1 - i_sw_start - i_trough + 1)
                        event.rise_time_ms = float(event.element_rise_length_samples * dt)
                        events.append(event)
                        finalised_peak_indices_1.append(peak_index_1)
                        finalised_peak_times_ms.append(peak_time_ms)
                        finalised_peak_values.append(float(smoothed[peak_index_1 - 1]))
                        if debug_row is not None:
                            debug_row["decision"] = "accept"
                            debug_row["reason"] = "secondary_accept"
                            debug_row["accepted_peak_index"] = int(peak_index_1 - 1)
                            debug_row["accepted_amplitude"] = amp_full
                            decision_trace.append(debug_row)
                    elif debug_row is not None:
                        debug_row["decision"] = "reject"
                        debug_row["reason"] = "secondary_rise_shape_failed"
                        decision_trace.append(debug_row)
                elif debug_row is not None:
                    debug_row["decision"] = "reject"
                    debug_row["reason"] = "amplitude_out_of_bounds"
                    decision_trace.append(debug_row)
        elif debug_row is not None:
            debug_row["decision"] = "reject"
            debug_row["reason"] = "higher_intervening_peak"
            decision_trace.append(debug_row)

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


def _neighbor_bounds(events: list[Event], peak_index: int, trace_size: int) -> tuple[int, int]:
    lower_bound = 0
    upper_bound = trace_size - 1
    for event in events:
        if event.peak_index <= peak_index:
            lower_bound = max(lower_bound, event.peak_index)
        elif event.peak_index >= peak_index:
            upper_bound = min(upper_bound, event.peak_index)
            break
    return lower_bound, upper_bound


def add_event(
    recording: Recording,
    settings: DetectionSettings,
    events: list[Event],
    peak_index: int,
    trace_override: np.ndarray | None = None,
) -> list[Event]:
    trace = select_signal(recording, settings, trace_override=trace_override)
    lower_bound, upper_bound = _neighbor_bounds(events, peak_index, trace.size)
    local_segment = trace[lower_bound : upper_bound + 1]
    if local_segment.size < 3:
        return events

    peak_offsets = _matlab_like_find_peaks(local_segment)
    if peak_offsets.size == 0:
        return events
    candidate_indices = lower_bound + peak_offsets
    nearest_peak = int(candidate_indices[np.argmin(np.abs(candidate_indices - peak_index))])
    if nearest_peak == lower_bound or nearest_peak == upper_bound:
        return events

    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    trough_offset = int(round(0.2 * baseline_samples))
    baseline = _measure_baseline(
        trace,
        nearest_peak,
        lower_bound,
        baseline_samples,
        lower_bound if lower_bound > 0 else None,
        trough_offset,
    )
    if baseline is None:
        return events
    baseline_start, baseline_end, baseline_value = baseline
    event = _build_event(recording, settings, trace, nearest_peak, baseline_end, baseline_start, baseline_value)
    if event is None:
        return events

    corrected = _correct_baseline_distance(recording, settings, trace, [e for e in events if e.peak_index < event.peak_index], event, baseline_samples)
    if corrected is None:
        return events
    updated = events + [corrected]
    updated.sort(key=lambda item: item.peak_index)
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

    trace = select_signal(recording, settings, trace_override=trace_override)
    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    baseline_end_index = max(
        baseline_samples,
        min(event.peak_index - 1, baseline_index - 1 + int(round(0.5 * baseline_samples))),
    )
    baseline_start_index = baseline_end_index - baseline_samples + 1
    baseline_window = trace[baseline_start_index : baseline_end_index + 1]
    if baseline_window.size == 0:
        return events

    baseline_value = float(np.mean(baseline_window))
    updated_event = _build_event(
        recording,
        settings,
        trace,
        event.peak_index,
        baseline_end_index,
        baseline_start_index,
        baseline_value,
    )
    if updated_event is None:
        return events
    updated_events = events.copy()
    updated_events[event_index] = updated_event
    return updated_events


def detect_smoothed_trace(recording: Recording, settings: DetectionSettings, trace_override: np.ndarray | None = None) -> np.ndarray:
    return smooth_trace(select_signal(recording, settings, trace_override=trace_override), recording.sample_interval_ms, settings.smooth_window_ms)
