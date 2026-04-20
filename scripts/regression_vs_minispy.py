from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import minisPy
import matlab
import numpy as np

from minis_python.abf_io import load_recording
from minis_python.analysis import analyze_events
from minis_python.detector import _matlab_like_find_peaks, detect_events, detect_smoothed_trace
from minis_python.filtering import filter_trace
from minis_python.models import DetectionSettings, ExclusionSettings, FilterSettings


def build_reference_input(abf_path: str, settings: DetectionSettings) -> dict[str, object]:
    return {
        "task": "detectionHeadless",
        "loadTargetFileInput": abf_path,
        "loadNoiseFileInput": abf_path,
        "tau_PSPm": "50",
        "tau_m": "13.5288",
        "L": "0.6",
        "loSimAmp": "0.01",
        "maxAmpBottomErr": "726.387",
        "maxAmpBottomDev": "136.34",
        "maxAmpTopErr": "120.003",
        "maxAmpMidErr": "247.006",
        "maxAmpMidDev": "36.3331",
        "maxAmpTopDev": "19.9999",
        "SDupbound": "",
        "maxErr": "2260.41",
        "SDlobound": "",
        "maxRTErr": "939.702",
        "maxAmpErr": "1001.71",
        "maxDevAmp": "201.701",
        "maxDevRT": "333.014",
        "maxDev": "196.339",
        "distBaseline": "Subtracted",
        "distType": "Normal",
        "voltageClamp": False,
        "downGoing": False,
        "pulseDuration": "0.5",
        "RTbinSize": "0.5",
        "RTint": settings.rt_interval_label,
        "endGlitchNoise": "...",
        "startGlitchNoise": "...",
        "endPulseNoise": "...",
        "startPulseNoise": "...",
        "endGlitchTarget": "...",
        "startGlitchTarget": "...",
        "endPulseTarget": "...",
        "startPulseTarget": "...",
        "smoothWindow": str(settings.smooth_window_ms),
        "Ampupbound": str(settings.amplitude_upper_bound),
        "Amplobound": str(settings.amplitude_lower_bound),
        "peakIntegrationPeriod": str(settings.peak_integration_period_ms),
        "baselineDuration": str(settings.baseline_duration_ms),
        "maxTimeToPeak": str(settings.max_time_to_peak_ms),
        "filtering": "on",
        "filtfs": "50, 150",
        "options": {
            "bounds": matlab.double([
                [0, 0, 0.05, 0.0001, 0.0003, 0, 0, 0, -1, 0, 0, -0.0001, 0, 0, -1, 0, 0, -0.0001, 0, 0, -1, 0, 0, -0.0001],
                [0, 0, 0.05, 0.0001, 0.0003, 0, 0.0001, 0.0001, 1, 0.0010, 0.0010, 0.0001, 0.0001, 0.0001, 1.0000, 0.0010, 0.0010, 0.0001, 0.0001, 0.0001, 1, 0.0010, 0.0010, 0.0001],
            ]),
            "nGenerations": 200,
            "parallelCores": "max",
            "fullParallel": True,
            "tauRange": True,
            "cluster": False,
            "cliff": False,
            "figureDisplay": False,
            "clusterProfile": "local",
            "SDlobound": False,
            "SDupbound": False,
        },
    }


def mean_abs(values: list[float]) -> float | None:
    if not values:
        return None
    return float(sum(abs(value) for value in values) / len(values))


def py_number(value):
    if value is None:
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def first_event_report(
    python_events,
    matlab_minis,
    limit: int = 15,
) -> list[dict[str, object]]:
    report: list[dict[str, object]] = []
    matlab_times = [float(row[1]) for row in matlab_minis]
    for index in range(min(limit, max(len(python_events), len(matlab_minis)))):
        python_event = python_events[index] if index < len(python_events) else None
        matlab_event = matlab_minis[index] if index < len(matlab_minis) else None

        nearest_index = None
        nearest_delta = None
        if python_event is not None and matlab_times:
            nearest_index = min(range(len(matlab_times)), key=lambda j: abs(matlab_times[j] - python_event.peak_time_ms))
            nearest_delta = abs(matlab_times[nearest_index] - python_event.peak_time_ms)

        report.append(
            {key: py_number(value) for key, value in {
                "index": index,
                "python_peak_ms": None if python_event is None else python_event.peak_time_ms,
                "python_peak_index": None if python_event is None else python_event.peak_index,
                "python_amplitude": None if python_event is None else python_event.amplitude,
                "python_baseline_start": None if python_event is None else python_event.baseline_start_index,
                "python_baseline_end": None if python_event is None else python_event.baseline_end_index,
                "python_rt_ms": None if python_event is None else python_event.rt_interval_ms,
                "matlab_peak_ms": None if matlab_event is None else float(matlab_event[1]),
                "matlab_peak_index": None if matlab_event is None else int(float(matlab_event[2])) - 1,
                "matlab_amplitude": None if matlab_event is None else float(matlab_event[3]),
                "matlab_baseline_start": None if matlab_event is None else int(float(matlab_event[7])) - 1,
                "matlab_baseline_end": None if matlab_event is None else int(float(matlab_event[8])) - 1,
                "matlab_rt_ms": None if matlab_event is None else float(matlab_event[11]),
                "nearest_matlab_index_for_python": py_number(nearest_index),
                "nearest_matlab_peak_delta_ms": py_number(nearest_delta),
            }.items()}
        )
    return report


def python_early_trace_report(recording, settings, exclusions, filter_settings) -> dict[str, object]:
    source = recording.trace
    filtered = filter_trace(recording, source, filter_settings, exclusions)
    smoothed = detect_smoothed_trace(recording, settings, trace_override=filtered)
    peak_indices = _matlab_like_find_peaks(smoothed)
    baseline_samples = max(1, int(round(settings.baseline_duration_ms / recording.sample_interval_ms)))
    max_search_samples = max(1, int(np.floor(settings.max_time_to_peak_ms / recording.sample_interval_ms)))
    refractory_samples = max(1, int(np.ceil(settings.peak_integration_period_ms / recording.sample_interval_ms)))
    exclusion_radius = max_search_samples + baseline_samples
    from minis_python.exclusions import expanded_detection_mask

    excluded = expanded_detection_mask(recording, exclusions, exclusion_radius)
    excluded[: max(0, max_search_samples + refractory_samples - 1)] = True
    kept = peak_indices[~excluded[peak_indices]]
    sample_limit = min(source.size, int(np.floor(40.0 / recording.sample_interval_ms)) + 1)
    return {
        "dt": recording.sample_interval_ms,
        "sample_limit": sample_limit,
        "start_time_ms": 0.0,
        "end_time_ms": (sample_limit - 1) * recording.sample_interval_ms,
        "startup_exclusion_end_index": max(0, max_search_samples + refractory_samples - 2),
        "raw_first_40ms": source[:sample_limit].tolist(),
        "filtered_first_40ms": filtered[:sample_limit].tolist(),
        "smoothed_first_40ms": smoothed[:sample_limit].tolist(),
        "excluded_mask_first_40ms": excluded[:sample_limit].astype(int).tolist(),
        "orig_peak_indices_first_40ms": peak_indices[peak_indices < sample_limit].tolist(),
        "init_peak_indices_first_40ms": kept[kept < sample_limit].tolist(),
        "orig_peak_times_first_40ms": (peak_indices[peak_indices < sample_limit] * recording.sample_interval_ms).tolist(),
        "init_peak_times_first_40ms": (kept[kept < sample_limit] * recording.sample_interval_ms).tolist(),
    }


def python_candidate_trace_report(recording, settings, exclusions, filtered, limit: int = 50) -> dict[str, object]:
    decision_trace: list[dict[str, object]] = []
    detect_events(
        recording,
        settings,
        exclusions,
        trace_override=filtered,
        decision_trace=decision_trace,
        decision_trace_limit=limit,
    )
    return {"candidates": decision_trace}


def matlab_early_trace_report(abf_path: str, minis_repo: str, project_root: str) -> dict[str, object]:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as handle:
        output_path = handle.name
    try:
        matlab_cmd = (
            "addpath('{project_root_scripts}'); "
            "matlab_early_trace_dump('{abf}','{minis_repo}','{output}');"
        ).format(
            project_root_scripts=str(Path(project_root, "scripts")).replace("\\", "/"),
            abf=abf_path.replace("\\", "/"),
            minis_repo=minis_repo.replace("\\", "/"),
            output=output_path.replace("\\", "/"),
        )
        subprocess.run(
            ["matlab", "-batch", matlab_cmd],
            check=True,
            cwd=minis_repo,
            env=os.environ.copy(),
        )
        return json.loads(Path(output_path).read_text())
    finally:
        try:
            Path(output_path).unlink()
        except FileNotFoundError:
            pass


def matlab_candidate_trace_report(abf_path: str, minis_repo: str, project_root: str, limit: int = 50) -> dict[str, object]:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as handle:
        output_path = handle.name
    try:
        matlab_cmd = (
            "addpath('{project_root_scripts}'); "
            "matlab_candidate_trace_dump('{abf}','{minis_repo}','{output}',{limit});"
        ).format(
            project_root_scripts=str(Path(project_root, "scripts")).replace("\\", "/"),
            abf=abf_path.replace("\\", "/"),
            minis_repo=minis_repo.replace("\\", "/"),
            output=output_path.replace("\\", "/"),
            limit=limit,
        )
        subprocess.run(
            ["matlab", "-batch", matlab_cmd],
            check=True,
            cwd=minis_repo,
            env=os.environ.copy(),
        )
        return json.loads(Path(output_path).read_text())
    finally:
        try:
            Path(output_path).unlink()
        except FileNotFoundError:
            pass


def early_trace_comparison(python_report: dict[str, object], matlab_report: dict[str, object]) -> dict[str, object]:
    sample_limit = min(int(python_report["sample_limit"]), int(matlab_report["sample_limit"]))
    filtered_py = np.asarray(python_report["filtered_first_40ms"][:sample_limit], dtype=float)
    filtered_mat = np.asarray(matlab_report["filtered_first_40ms"][:sample_limit], dtype=float)
    smoothed_py = np.asarray(python_report["smoothed_first_40ms"][:sample_limit], dtype=float)
    smoothed_mat = np.asarray(matlab_report["smoothed_first_40ms"][:sample_limit], dtype=float)
    return {
        "sample_limit": sample_limit,
        "filtered_mean_abs_diff": float(np.mean(np.abs(filtered_py - filtered_mat))),
        "filtered_max_abs_diff": float(np.max(np.abs(filtered_py - filtered_mat))),
        "smoothed_mean_abs_diff": float(np.mean(np.abs(smoothed_py - smoothed_mat))),
        "smoothed_max_abs_diff": float(np.max(np.abs(smoothed_py - smoothed_mat))),
        "python_orig_peak_times_first_40ms": python_report["orig_peak_times_first_40ms"],
        "matlab_orig_peak_times_first_40ms": matlab_report["orig_peak_times_first_40ms"],
        "python_init_peak_times_first_40ms": python_report["init_peak_times_first_40ms"],
        "matlab_init_peak_times_first_40ms": matlab_report["init_peak_times_first_40ms"],
        "python_startup_exclusion_end_index": python_report["startup_exclusion_end_index"],
        "matlab_startup_exclusion_end_index": matlab_report["startup_exclusion_end_index"],
    }


def findpeaks_parity_report(python_report: dict[str, object], matlab_report: dict[str, object]) -> dict[str, object]:
    python_smoothed = np.asarray(python_report["smoothed_first_40ms"], dtype=float)
    matlab_smoothed = np.asarray(matlab_report["smoothed_first_40ms"], dtype=float)
    python_custom = _matlab_like_find_peaks(python_smoothed).tolist()
    matlab_custom = _matlab_like_find_peaks(matlab_smoothed).tolist()
    python_reported = [int(index) for index in python_report["orig_peak_indices_first_40ms"]]
    matlab_reported = [int(index) for index in matlab_report["orig_peak_indices_first_40ms"]]
    return {
        "python_custom_peaks_first_40ms": python_custom,
        "python_reported_peaks_first_40ms": python_reported,
        "python_custom_matches_reported": python_custom == python_reported,
        "matlab_custom_peaks_first_40ms": matlab_custom,
        "matlab_reported_peaks_first_40ms": matlab_reported,
        "matlab_custom_matches_reported": matlab_custom == matlab_reported,
        "python_missing_vs_matlab_on_python_signal": [index for index in matlab_reported if index not in python_custom],
        "matlab_missing_vs_python_on_matlab_signal": [index for index in python_reported if index not in matlab_custom],
    }


def first_candidate_mismatch(
    python_report: dict[str, object],
    matlab_report: dict[str, object],
) -> dict[str, object] | None:
    python_candidates = python_report.get("candidates", [])
    matlab_candidates = matlab_report.get("candidates", [])
    candidate_count = min(len(python_candidates), len(matlab_candidates))
    for index in range(candidate_count):
        py = python_candidates[index]
        mat = matlab_candidates[index]
        py_peak = py.get("candidate_peak_index")
        mat_peak = mat.get("candidate_peak_index")
        if py_peak != mat_peak:
            return {
                "candidate_row": index,
                "mismatch_type": "candidate_peak_index",
                "python_candidate": py,
                "matlab_candidate": mat,
            }
        for field in (
            "decision",
            "reason",
            "i_sw_start",
            "i_trough",
            "trial_bl_start",
            "trial_bl_end",
            "higher_intervening",
        ):
            if py.get(field) != mat.get(field):
                return {
                    "candidate_row": index,
                    "mismatch_type": field,
                    "python_candidate": py,
                    "matlab_candidate": mat,
                }
    if len(python_candidates) != len(matlab_candidates):
        return {
            "candidate_row": candidate_count,
            "mismatch_type": "candidate_trace_length",
            "python_candidate_count": len(python_candidates),
            "matlab_candidate_count": len(matlab_candidates),
        }
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--abf", required=True)
    parser.add_argument("--minis-repo", default=r"c:\Users\Cassandra\Documents\CODE\minis")
    args = parser.parse_args()

    abf_path = str(Path(args.abf).resolve())
    project_root = str(Path(__file__).resolve().parents[1])
    settings = DetectionSettings()
    exclusions = ExclusionSettings()
    filter_settings = FilterSettings(enabled=True, stopband_frequencies_hz="50, 150", bandwidth_hz=1.0, filter_order=2)

    recording = load_recording(abf_path)
    filtered = filter_trace(recording, recording.trace, filter_settings, exclusions)
    python_events = detect_events(recording, settings, exclusions, trace_override=filtered)
    display = detect_smoothed_trace(recording, settings, trace_override=filtered)
    python_analysis = analyze_events(recording, python_events, settings, exclusions, trace_override=display)

    package = minisPy.initialize()
    _, output = package.minisHeadless(build_reference_input(abf_path, settings), nargout=2)
    package.terminate()

    matlab_minis = output["minisArray"]
    matlab_times = [float(row[1]) for row in matlab_minis]
    matlab_amps = [float(row[3]) for row in matlab_minis]
    matlab_rt = [float(row[11]) for row in matlab_minis]
    python_times = [event.peak_time_ms for event in python_events]
    python_amps = [event.amplitude for event in python_events]
    python_rt = [event.rt_interval_ms for event in python_events]

    matches: list[tuple[int, int, float]] = []
    j = 0
    for i, peak_time in enumerate(python_times):
        while j + 1 < len(matlab_times) and abs(matlab_times[j + 1] - peak_time) <= abs(matlab_times[j] - peak_time):
            j += 1
        diff = abs(matlab_times[j] - peak_time)
        if diff <= 0.5:
            matches.append((i, j, diff))

    amplitude_diffs = [python_amps[i] - matlab_amps[j] for i, j, _ in matches]
    rt_diffs = [python_rt[i] - matlab_rt[j] for i, j, _ in matches]
    peak_diffs = [diff for _, _, diff in matches]
    python_trace = python_early_trace_report(recording, settings, exclusions, filter_settings)
    matlab_trace = matlab_early_trace_report(abf_path, str(Path(args.minis_repo).resolve()), project_root)
    python_candidate_trace = python_candidate_trace_report(recording, settings, exclusions, filtered)
    matlab_candidate_trace = matlab_candidate_trace_report(abf_path, str(Path(args.minis_repo).resolve()), project_root)

    result = {
        "abf_path": abf_path,
        "python_event_count": len(python_events),
        "matlab_event_count": len(matlab_times),
        "count_delta": len(python_events) - len(matlab_times),
        "first_python_peak_ms": None if not python_events else python_events[0].peak_time_ms,
        "first_matlab_peak_ms": None if not matlab_times else matlab_times[0],
        "matched_events_within_0_5_ms": len(matches),
        "mean_peak_time_diff_ms": mean_abs(peak_diffs),
        "mean_amplitude_diff_matched": mean_abs(amplitude_diffs),
        "mean_rt_diff_ms_matched": mean_abs(rt_diffs),
        "python_analysis_event_count": None if python_analysis is None else python_analysis.event_count,
        "python_analysis_tau_ms": None if python_analysis is None else python_analysis.average_tau_ms,
        "first_events": first_event_report(python_events, matlab_minis),
        "early_trace_comparison": early_trace_comparison(python_trace, matlab_trace),
        "findpeaks_parity": findpeaks_parity_report(python_trace, matlab_trace),
        "candidate_trace_first_mismatch": first_candidate_mismatch(python_candidate_trace, matlab_candidate_trace),
        "python_candidate_trace": python_candidate_trace,
        "matlab_candidate_trace": matlab_candidate_trace,
        "python_early_trace": python_trace,
        "matlab_early_trace": matlab_trace,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
