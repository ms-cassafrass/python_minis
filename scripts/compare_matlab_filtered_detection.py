from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from minis_python.abf_io import load_recording
from minis_python.detector import detect_events
from minis_python.matlab_filtering import matlab_filter_trace, matlab_load_and_filter_abf
from minis_python.models import DetectionSettings, ExclusionSettings, FilterSettings


def run_matlab_detect(abf_path: Path, minis_repo: Path, project_root: Path, matlab_executable: str) -> dict[str, np.ndarray]:
    with tempfile.TemporaryDirectory(prefix="minis_matlab_detect_") as temp_dir:
        output_path = Path(temp_dir) / "matlab_detect.mat"
        matlab_cmd = (
            "addpath('{scripts}'); "
            "matlab_detect_full_dump('{abf}','{repo}','{output}');"
        ).format(
            scripts=str(project_root / "scripts").replace("\\", "/"),
            abf=str(abf_path).replace("\\", "/"),
            repo=str(minis_repo).replace("\\", "/"),
            output=str(output_path).replace("\\", "/"),
        )
        subprocess.run([matlab_executable, "-batch", matlab_cmd], check=True, cwd=str(project_root))
        return loadmat(output_path)


def match_by_time(python_times: list[float], matlab_times: list[float], tolerance_ms: float) -> tuple[list[tuple[int, int, float]], list[int], list[int]]:
    matches: list[tuple[int, int, float]] = []
    used_matlab: set[int] = set()
    matlab_start = 0
    for python_index, peak_time in enumerate(python_times):
        while matlab_start < len(matlab_times) and matlab_times[matlab_start] < peak_time - tolerance_ms:
            matlab_start += 1
        best_index = None
        best_delta = None
        cursor = matlab_start
        while cursor < len(matlab_times) and matlab_times[cursor] <= peak_time + tolerance_ms:
            if cursor not in used_matlab:
                delta = abs(matlab_times[cursor] - peak_time)
                if best_delta is None or delta < best_delta:
                    best_index = cursor
                    best_delta = delta
            cursor += 1
        if best_index is not None and best_delta is not None:
            matches.append((python_index, best_index, best_delta))
            used_matlab.add(best_index)
    used_python = {python_index for python_index, _, _ in matches}
    python_only = [index for index in range(len(python_times)) if index not in used_python]
    matlab_only = [index for index in range(len(matlab_times)) if index not in used_matlab]
    return matches, python_only, matlab_only


def first_sequence_divergence(python_times: list[float], matlab_times: list[float], tolerance_ms: float) -> dict[str, object] | None:
    for index in range(min(len(python_times), len(matlab_times))):
        delta = python_times[index] - matlab_times[index]
        if abs(delta) > tolerance_ms:
            return {
                "row": index,
                "python_peak_ms": python_times[index],
                "matlab_peak_ms": matlab_times[index],
                "delta_ms": delta,
                "python_window_ms": python_times[max(0, index - 5) : index + 6],
                "matlab_window_ms": matlab_times[max(0, index - 5) : index + 6],
            }
    if len(python_times) != len(matlab_times):
        return {"row": min(len(python_times), len(matlab_times)), "reason": "length_delta"}
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Python detection on MATLAB-filtered trace against MATLAB detectMinis output.")
    parser.add_argument("--abf", required=True)
    parser.add_argument("--minis-repo", default=r"c:\Users\Cassandra\Documents\CODE\minis")
    parser.add_argument("--matlab", default="matlab")
    parser.add_argument("--tolerance-ms", type=float, default=0.5)
    parser.add_argument(
        "--python-loaded-trace",
        action="store_true",
        help="Filter the pyabf-loaded Python trace with MATLAB. Default uses MATLAB loadABF plus filterMinis.",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    abf_path = Path(args.abf).resolve()
    minis_repo = Path(args.minis_repo).resolve()

    detection = DetectionSettings()
    exclusions = ExclusionSettings()
    filtering = FilterSettings(enabled=True, stopband_frequencies_hz="50, 150", bandwidth_hz=1.0, filter_order=2)

    recording = load_recording(abf_path)
    if args.python_loaded_trace:
        filtered = matlab_filter_trace(recording, recording.trace, filtering, exclusions, minis_repo=minis_repo, matlab_executable=args.matlab)
        source_backend = "pyabf_trace_plus_matlab_filterMinis"
    else:
        _, filtered, matlab_dt, matlab_sweeps = matlab_load_and_filter_abf(
            abf_path,
            filtering,
            minis_repo=minis_repo,
            matlab_executable=args.matlab,
        )
        if abs(matlab_dt - recording.sample_interval_ms) > 1e-9:
            raise RuntimeError(f"MATLAB dt {matlab_dt} differs from pyabf dt {recording.sample_interval_ms}")
        if matlab_sweeps != recording.sweep_count:
            raise RuntimeError(f"MATLAB sweep count {matlab_sweeps} differs from pyabf sweep count {recording.sweep_count}")
        source_backend = "matlab_loadABF_plus_filterMinis"
    python_events = detect_events(recording, detection, exclusions, trace_override=filtered)
    python_times = [float(event.peak_time_ms) for event in python_events]

    matlab_payload = run_matlab_detect(abf_path, minis_repo, project_root, args.matlab)
    minis = np.asarray(matlab_payload["minis"], dtype=float)
    matlab_times = [float(value) for value in minis[:, 1]]

    matches, python_only, matlab_only = match_by_time(python_times, matlab_times, args.tolerance_ms)
    peak_diffs = [diff for _, _, diff in matches]
    report = {
        "abf_path": str(abf_path),
        "tolerance_ms": args.tolerance_ms,
        "source_backend": source_backend,
        "python_event_count": len(python_times),
        "matlab_event_count": len(matlab_times),
        "count_delta": len(python_times) - len(matlab_times),
        "matched_events": len(matches),
        "mean_abs_peak_delta_ms": None if not peak_diffs else float(np.mean(np.abs(peak_diffs))),
        "max_abs_peak_delta_ms": None if not peak_diffs else float(np.max(np.abs(peak_diffs))),
        "first_sequence_divergence": first_sequence_divergence(python_times, matlab_times, args.tolerance_ms),
        "python_only_first_25": [
            {
                "python_row": int(index),
                "peak_ms": python_times[index],
                "nearest_matlab_delta_ms": None if not matlab_times else float(min(abs(t - python_times[index]) for t in matlab_times)),
            }
            for index in python_only[:25]
        ],
        "matlab_only_first_25": [
            {
                "matlab_row": int(index),
                "peak_ms": matlab_times[index],
                "nearest_python_delta_ms": None if not python_times else float(min(abs(t - matlab_times[index]) for t in python_times)),
            }
            for index in matlab_only[:25]
        ],
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
