from __future__ import annotations

import argparse
import json
from pathlib import Path

from minis_python.abf_io import load_recording
from minis_python.analysis import analyze_events
from minis_python.detector import detect_events, detect_smoothed_trace
from minis_python.matlab_filtering import matlab_filter_trace, matlab_load_and_filter_abf
from minis_python.models import DetectionSettings, ExclusionSettings, FilterSettings


def py_value(value: object) -> object:
    if hasattr(value, "item"):
        return value.item()
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Python detection on a MATLAB filterMinis-filtered trace.")
    parser.add_argument("--abf", required=True, help="ABF recording to load")
    parser.add_argument("--minis-repo", default=r"c:\Users\Cassandra\Documents\CODE\minis")
    parser.add_argument("--frequencies", default="50, 150")
    parser.add_argument("--matlab", default="matlab", help="MATLAB executable name or path")
    parser.add_argument(
        "--python-loaded-trace",
        action="store_true",
        help="Filter the pyabf-loaded Python trace with MATLAB. By default MATLAB also loads the ABF for stricter parity.",
    )
    args = parser.parse_args()

    recording = load_recording(args.abf)
    detection = DetectionSettings()
    exclusions = ExclusionSettings()
    filtering = FilterSettings(enabled=True, stopband_frequencies_hz=args.frequencies, bandwidth_hz=1.0, filter_order=2)

    if args.python_loaded_trace:
        source_trace = recording.current if detection.voltage_clamp else recording.trace
        filtered = matlab_filter_trace(
            recording,
            source_trace,
            filtering,
            exclusions,
            minis_repo=args.minis_repo,
            matlab_executable=args.matlab,
        )
        filter_backend = "matlab_filterMinis_on_pyabf_trace"
    else:
        _, filtered, matlab_dt, matlab_sweeps = matlab_load_and_filter_abf(
            args.abf,
            filtering,
            minis_repo=args.minis_repo,
            matlab_executable=args.matlab,
        )
        if abs(matlab_dt - recording.sample_interval_ms) > 1e-9:
            raise RuntimeError(f"MATLAB dt {matlab_dt} differs from pyabf dt {recording.sample_interval_ms}")
        if matlab_sweeps != recording.sweep_count:
            raise RuntimeError(f"MATLAB sweep count {matlab_sweeps} differs from pyabf sweep count {recording.sweep_count}")
        filter_backend = "matlab_loadABF_filterMinis"
    events = detect_events(recording, detection, exclusions, trace_override=filtered)
    smoothed = detect_smoothed_trace(recording, detection, trace_override=filtered)
    analysis = analyze_events(recording, events, detection, exclusions, trace_override=smoothed)

    payload = {
        "abf_path": str(Path(args.abf).resolve()),
        "sample_interval_ms": recording.sample_interval_ms,
        "sweep_count": recording.sweep_count,
        "filter_backend": filter_backend,
        "filter_frequencies_hz": args.frequencies,
        "event_count": len(events),
        "first_peak_ms": None if not events else events[0].peak_time_ms,
        "last_peak_ms": None if not events else events[-1].peak_time_ms,
        "mean_amplitude": None if analysis is None else analysis.mean_amplitude,
        "median_amplitude": None if analysis is None else analysis.median_amplitude,
        "mean_rise_time_ms": None if analysis is None else analysis.mean_rise_time_ms,
        "median_rise_time_ms": None if analysis is None else analysis.median_rise_time_ms,
        "first_events": [
            {
                "peak_time_ms": py_value(event.peak_time_ms),
                "peak_index": py_value(event.peak_index),
                "amplitude": py_value(event.amplitude),
                "baseline_start_index": py_value(event.baseline_start_index),
                "baseline_end_index": py_value(event.baseline_end_index),
                "rt_interval_ms": py_value(event.rt_interval_ms),
            }
            for event in events[:15]
        ],
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
