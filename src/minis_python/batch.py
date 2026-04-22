from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .abf_io import load_recording
from .analysis import analyze_events
from .detector import detect_events, detect_smoothed_trace
from .filtering import filter_trace
from .matlab_filtering import matlab_filter_trace, matlab_load_and_filter_abf
from .models import DetectionSettings, ExclusionSettings, FilterSettings, Recording


@dataclass(slots=True)
class BatchResult:
    file_name: str
    file_path: str
    sample_interval_ms: float
    sweep_count: int
    event_count: int
    mean_amplitude: float
    median_amplitude: float
    mean_rise_time_ms: float
    median_rise_time_ms: float


def run_batch_detection(
    paths: list[str | Path],
    detection_settings: DetectionSettings,
    exclusion_settings: ExclusionSettings,
    filter_settings: FilterSettings,
) -> list[BatchResult]:
    results: list[BatchResult] = []
    for path in paths:
        recording = load_recording(path)
        source_trace = recording.current if detection_settings.voltage_clamp else recording.trace
        working_trace = source_trace
        if filter_settings.enabled:
            if filter_settings.backend == "matlab_load_filter":
                raw_trace, working_trace, matlab_dt, matlab_sweeps = matlab_load_and_filter_abf(
                    path,
                    filter_settings,
                    minis_repo=filter_settings.matlab_repo_path,
                    matlab_executable=filter_settings.matlab_executable,
                )
                recording = Recording(
                    path=recording.path,
                    sample_interval_ms=matlab_dt,
                    trace=raw_trace,
                    current=recording.current if recording.current.size == raw_trace.size else raw_trace,
                    sweep_count=matlab_sweeps,
                    sweep_sample_count=int(raw_trace.size / matlab_sweeps) if matlab_sweeps else None,
                )
            elif filter_settings.backend == "matlab_filter":
                working_trace = matlab_filter_trace(
                    recording,
                    source_trace,
                    filter_settings,
                    exclusion_settings,
                    minis_repo=filter_settings.matlab_repo_path,
                    matlab_executable=filter_settings.matlab_executable,
                )
            else:
                working_trace = filter_trace(recording, source_trace, filter_settings, exclusion_settings)
        events = detect_events(recording, detection_settings, exclusion_settings, trace_override=working_trace)
        analysis_trace = detect_smoothed_trace(recording, detection_settings, trace_override=working_trace)
        analysis = analyze_events(recording, events, detection_settings, exclusion_settings, trace_override=analysis_trace)
        results.append(
            BatchResult(
                file_name=recording.path.name,
                file_path=str(recording.path),
                sample_interval_ms=float(recording.sample_interval_ms),
                sweep_count=int(recording.sweep_count),
                event_count=len(events),
                mean_amplitude=0.0 if analysis is None else analysis.mean_amplitude,
                median_amplitude=0.0 if analysis is None else analysis.median_amplitude,
                mean_rise_time_ms=0.0 if analysis is None else analysis.mean_rise_time_ms,
                median_rise_time_ms=0.0 if analysis is None else analysis.median_rise_time_ms,
            )
        )
    return results
