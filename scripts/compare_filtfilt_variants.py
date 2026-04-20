from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.signal import butter, buttord, filtfilt

from minis_python.abf_io import load_recording


def matlab_reference(trace: np.ndarray, dt: float, frequencies: list[float], project_root: Path) -> dict[str, object]:
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".json") as input_handle:
        json.dump(
            {
                "dt": dt,
                "frequencies": frequencies,
                "trace": trace.tolist(),
            },
            input_handle,
        )
        input_path = input_handle.name
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as output_handle:
        output_path = output_handle.name
    try:
        matlab_cmd = (
            "addpath('{scripts}'); "
            "matlab_filtfilt_reference_dump('{input}','{output}');"
        ).format(
            scripts=str(project_root / "scripts").replace("\\", "/"),
            input=input_path.replace("\\", "/"),
            output=output_path.replace("\\", "/"),
        )
        subprocess.run(
            ["matlab", "-batch", matlab_cmd],
            check=True,
            cwd=str(project_root),
        )
        return json.loads(Path(output_path).read_text())
    finally:
        Path(input_path).unlink(missing_ok=True)
        Path(output_path).unlink(missing_ok=True)


def scipy_coefficients(dt: float, frequency: float) -> tuple[int, np.ndarray, np.ndarray, np.ndarray]:
    nyq = (1000.0 / dt) / 2.0
    wp = [(frequency - 3.0) / nyq, (frequency + 3.0) / nyq]
    ws = [(frequency - 0.5) / nyq, (frequency + 0.5) / nyq]
    order, wn = buttord(wp, ws, gpass=0.01, gstop=3.0)
    order = min(max(1, int(order)), 2)
    b, a = butter(order, wn, btype="bandstop")
    return order, wn, b, a


def run_variants(trace: np.ndarray, coeffs: list[tuple[np.ndarray, np.ndarray]]) -> list[dict[str, object]]:
    variants: list[dict[str, object]] = []
    candidate_settings = [
        {"name": "default", "kwargs": {}},
        {"name": "pad_odd_15", "kwargs": {"padtype": "odd", "padlen": 15}},
        {"name": "pad_odd_12", "kwargs": {"padtype": "odd", "padlen": 12}},
        {"name": "pad_even_default", "kwargs": {"padtype": "even"}},
        {"name": "pad_constant_default", "kwargs": {"padtype": "constant"}},
        {"name": "pad_none", "kwargs": {"padtype": None}},
        {"name": "gust", "kwargs": {"method": "gust"}},
    ]
    for candidate in candidate_settings:
        filtered = trace.copy()
        try:
            for b, a in coeffs:
                filtered = filtfilt(b, a, filtered, **candidate["kwargs"])
        except Exception as exc:
            variants.append({"name": candidate["name"], "error": repr(exc)})
            continue
        variants.append({"name": candidate["name"], "filtered": filtered})
    return variants


def segment_report(filtered: np.ndarray, matlab_filtered: np.ndarray, centers: list[int]) -> dict[str, object]:
    report: dict[str, object] = {
        "mean_abs_diff": float(np.mean(np.abs(filtered - matlab_filtered))),
        "max_abs_diff": float(np.max(np.abs(filtered - matlab_filtered))),
    }
    for center in centers:
        start = max(0, center - 4)
        end = min(filtered.size, center + 5)
        report[f"window_{center}"] = {
            "indices": list(range(start, end)),
            "python": [float(value) for value in filtered[start:end]],
            "matlab": [float(value) for value in matlab_filtered[start:end]],
            "diff": [float(value) for value in filtered[start:end] - matlab_filtered[start:end]],
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--abf", required=True)
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--length", type=int, default=801)
    parser.add_argument("--frequencies", default="50,150")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    recording = load_recording(args.abf)
    frequencies = [float(piece.strip()) for piece in args.frequencies.split(",") if piece.strip()]
    trace = recording.trace[args.start_index : args.start_index + args.length].astype(float).copy()

    matlab = matlab_reference(trace, recording.sample_interval_ms, frequencies, project_root)
    matlab_results = matlab["results"]

    coeffs: list[tuple[np.ndarray, np.ndarray]] = []
    coefficient_report: list[dict[str, object]] = []
    for matlab_result in matlab_results:
        frequency = float(matlab_result["frequency"])
        order, wn, b, a = scipy_coefficients(recording.sample_interval_ms, frequency)
        coeffs.append((b, a))
        coefficient_report.append(
            {
                "frequency": frequency,
                "matlab_order": int(matlab_result["order"]),
                "python_order": order,
                "matlab_wn": matlab_result["wn"],
                "python_wn": wn.tolist(),
                "matlab_b": matlab_result["b"],
                "python_b": b.tolist(),
                "matlab_a": matlab_result["a"],
                "python_a": a.tolist(),
            }
        )

    matlab_filtered = np.asarray(matlab["final_filtered"], dtype=float)

    variant_reports: list[dict[str, object]] = []
    for variant in run_variants(trace, coeffs):
        if "error" in variant:
            variant_reports.append(variant)
            continue
        variant_reports.append(
            {
                "name": variant["name"],
                **segment_report(np.asarray(variant["filtered"], dtype=float), matlab_filtered, [479, 537]),
            }
        )

    print(
        json.dumps(
            {
                "coefficient_report": coefficient_report,
                "variant_reports": variant_reports,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
