from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import DetectionSettings, Event, Recording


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


def analyze_events(
    recording: Recording,
    events: list[Event],
    settings: DetectionSettings,
    trace_override: np.ndarray | None = None,
) -> AnalysisResult | None:
    if not events:
        return None

    trace = trace_override if trace_override is not None else (
        recording.current if settings.voltage_clamp else recording.trace
    )
    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    peak_window_samples = max(4, int(round(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    after_peak_samples = max(peak_window_samples * 2, baseline_samples * 2)
    total_samples = baseline_samples + after_peak_samples + 1

    snippets: list[np.ndarray] = []
    amplitudes: list[float] = []
    rise_times: list[float] = []
    for event in events:
        start = event.peak_index - baseline_samples
        end = event.peak_index + after_peak_samples + 1
        if start < 0 or end > trace.size:
            continue
        snippet = trace[start:end].astype(float).copy()
        snippet -= event.baseline_value
        if snippet.size != total_samples:
            continue
        snippets.append(snippet)
        amplitudes.append(float(event.amplitude))
        rise_times.append(float(event.rt_interval_ms))

    if not snippets:
        return None

    waveform_matrix = np.vstack(snippets)
    average_waveform = waveform_matrix.mean(axis=0)
    average_time_ms = (
        np.arange(total_samples, dtype=float) - baseline_samples
    ) * recording.sample_interval_ms

    rise_times_array = np.asarray(rise_times, dtype=float)
    bin_size_ms = 0.25 if np.nanmedian(rise_times_array) < 3.0 else 0.5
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
    )
