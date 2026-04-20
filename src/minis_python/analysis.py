from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .detector import smooth_trace
from .exclusions import exclusion_mask
from .models import DetectionSettings, Event, ExclusionSettings, Recording


@dataclass(slots=True)
class AnalysisResult:
    average_time_ms: np.ndarray
    average_waveform: np.ndarray
    rise_time_hist_counts: np.ndarray
    rise_time_hist_edges: np.ndarray
    event_count: int
    mean_amplitude: float
    median_amplitude: float
    mean_rise_time_ms: float
    median_rise_time_ms: float
    average_peak_value: float
    average_baseline_value: float
    average_tau_ms: float


def _top_decile_events(events: list[Event]) -> list[Event]:
    amplitudes = np.asarray([event.amplitude for event in events], dtype=float)
    threshold = float(np.percentile(amplitudes, 90))
    return [event for event in events if event.amplitude >= threshold]


def _estimate_tau_ms(waveform: np.ndarray, peak_index: int, baseline_value: float, amplitude: float, dt: float) -> float:
    waveform_norm = smooth_trace(waveform - baseline_value, dt, 5.0)
    post_peak = waveform_norm[peak_index:]
    if post_peak.size == 0:
        return float("nan")

    start_candidates = np.where(post_peak <= (2.0 / 3.0) * amplitude)[0]
    start_offset = int(start_candidates[0]) if start_candidates.size else 0
    start_value = post_peak[start_offset]
    end_candidates = np.where(post_peak <= start_value / np.e)[0]
    if end_candidates.size == 0:
        return float("nan")
    end_offset = int(end_candidates[0])
    return float(max(0, end_offset - start_offset) * dt)


def analyze_events(
    recording: Recording,
    events: list[Event],
    settings: DetectionSettings,
    exclusion_settings: ExclusionSettings,
    trace_override: np.ndarray | None = None,
) -> AnalysisResult | None:
    if not events:
        return None

    trace = trace_override if trace_override is not None else (
        recording.current if settings.voltage_clamp else recording.trace
    )
    top_events = _top_decile_events(events)
    if not top_events:
        return None

    decay_values = [event.decay_ms for event in top_events if np.isfinite(event.decay_ms)]
    tau_seed_ms = float(np.nanmedian(decay_values)) if decay_values else 10.0
    mid_wave = max(1, int(round((8.0 * tau_seed_ms) / recording.sample_interval_ms)))
    baseline_window_offset = max(1, int(round((7.0 * tau_seed_ms) / recording.sample_interval_ms)))
    exclusion = exclusion_mask(recording, exclusion_settings)

    snippets: list[np.ndarray] = []
    amplitudes = [float(event.amplitude) for event in events]
    rise_times = [float(event.rt_interval_ms) for event in events]
    for event in top_events:
        if np.any(exclusion[max(0, event.peak_index - mid_wave) : min(trace.size, event.peak_index + mid_wave + 1)]):
            continue
        start = event.peak_index - mid_wave
        end = event.peak_index + mid_wave + 1
        if start < 0 or end > trace.size:
            continue
        snippets.append(trace[start:end].astype(float).copy())

    if not snippets:
        return None

    waveform_matrix = np.vstack(snippets)
    average_waveform = waveform_matrix.mean(axis=0)
    average_time_ms = (np.arange(average_waveform.size, dtype=float) - mid_wave) * recording.sample_interval_ms

    peak_search_start = max(0, mid_wave - 100)
    peak_search_end = min(average_waveform.size, mid_wave + 2)
    local_peak_offset = int(np.argmax(average_waveform[peak_search_start:peak_search_end]))
    peak_index = peak_search_start + local_peak_offset
    half_baseline = max(1, int(round(settings.baseline_duration_ms / (2.0 * recording.sample_interval_ms))))
    bl1 = average_waveform[
        max(0, peak_index - baseline_window_offset - half_baseline + 1) : max(1, peak_index - baseline_window_offset + half_baseline)
    ]
    bl2 = average_waveform[
        min(average_waveform.size - 1, peak_index + baseline_window_offset - half_baseline) : min(average_waveform.size, peak_index + baseline_window_offset + half_baseline)
    ]
    if bl1.size == 0 or bl2.size == 0:
        baseline_value = float(np.mean(average_waveform[: max(1, mid_wave // 2)]))
    else:
        baseline_value = float((np.mean(bl1) + np.mean(bl2)) / 2.0)
    peak_value = float(average_waveform[peak_index])
    average_amplitude = peak_value - baseline_value
    average_tau_ms = _estimate_tau_ms(average_waveform, peak_index, baseline_value, average_amplitude, recording.sample_interval_ms)

    rise_times_array = np.asarray(rise_times, dtype=float)
    bin_size_ms = 0.25 if settings.rise_time_bin_size_ms <= 0.25 else 0.5
    max_edge = max(bin_size_ms, float(np.nanmax(rise_times_array)) + bin_size_ms)
    edges = np.arange(0.0, max_edge + bin_size_ms, bin_size_ms)
    counts, edges = np.histogram(rise_times_array, bins=edges)

    amplitudes_array = np.asarray(amplitudes, dtype=float)
    return AnalysisResult(
        average_time_ms=average_time_ms,
        average_waveform=average_waveform,
        rise_time_hist_counts=counts.astype(float),
        rise_time_hist_edges=edges.astype(float),
        event_count=int(amplitudes_array.size),
        mean_amplitude=float(np.mean(amplitudes_array)),
        median_amplitude=float(np.median(amplitudes_array)),
        mean_rise_time_ms=float(np.mean(rise_times_array)),
        median_rise_time_ms=float(np.median(rise_times_array)),
        average_peak_value=peak_value,
        average_baseline_value=baseline_value,
        average_tau_ms=average_tau_ms,
    )
