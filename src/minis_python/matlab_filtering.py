from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import loadmat, savemat

from .filtering import parse_stopband_frequencies
from .matlab_worker_client import get_global_worker
from .models import ExclusionSettings, FilterSettings, Recording


def _default_minis_repo() -> Path:
    configured = os.environ.get("MINIS_MATLAB_REPO")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "minis"


def _parse_exclusion_values(raw: str) -> np.ndarray:
    values: list[float] = []
    for piece in raw.split(","):
        value = piece.strip()
        if value and value != "...":
            values.append(float(value))
    return np.asarray(values, dtype=float)


def _matlab_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("QT_QPA_PLATFORM", None)
    env.pop("PYSIDE6_OPTION_PYTHON_ENUM", None)
    path_parts = [
        part
        for part in env.get("PATH", "").split(os.pathsep)
        if "pyside6" not in part.lower()
    ]
    env["PATH"] = os.pathsep.join(path_parts)
    return env


def _run_matlab_batch(matlab_executable: str, matlab_cmd: str, cwd: Path) -> None:
    worker = get_global_worker()
    if worker is not None:
        worker.run_batch(matlab_executable, matlab_cmd, cwd)
        return
    subprocess.run([matlab_executable, "-batch", matlab_cmd], check=True, cwd=str(cwd), env=_matlab_subprocess_env())


def matlab_filter_trace(
    recording: Recording,
    trace: np.ndarray,
    settings: FilterSettings,
    exclusion_settings: ExclusionSettings | None = None,
    minis_repo: str | Path | None = None,
    matlab_executable: str = "matlab",
) -> np.ndarray:
    """Filter a trace with MATLAB minis `filterMinis.m`.

    This bridge is intentionally file-based rather than MATLAB Engine-based so
    parity tests and production runs do not depend on a Python-version-specific
    MATLAB Engine installation.
    """
    if not settings.enabled:
        return trace.astype(float).copy()

    minis_repo_path = Path(minis_repo) if minis_repo is not None else _default_minis_repo()
    source_code = minis_repo_path / "source_code" / "filterMinis.m"
    if not source_code.exists():
        raise FileNotFoundError(f"MATLAB minis repo not found or missing filterMinis.m: {source_code}")

    project_root = Path(__file__).resolve().parents[2]
    bridge_script = project_root / "scripts" / "matlab_filter_trace_from_mat.m"
    if not bridge_script.exists():
        raise FileNotFoundError(f"MATLAB filter bridge script is missing: {bridge_script}")

    frequencies = ", ".join(str(value).rstrip("0").rstrip(".") for value in parse_stopband_frequencies(settings.stopband_frequencies_hz))
    exclusions = exclusion_settings if exclusion_settings is not None and exclusion_settings.enabled else ExclusionSettings()

    with tempfile.TemporaryDirectory(prefix="minis_matlab_filter_") as temp_dir:
        input_path = Path(temp_dir) / "input.mat"
        output_path = Path(temp_dir) / "output.mat"
        savemat(
            input_path,
            {
                "trace": np.asarray(trace, dtype=float).reshape(-1, 1),
                "dt": float(recording.sample_interval_ms),
                "nSweeps": int(max(1, recording.sweep_count)),
                "startPulse": _parse_exclusion_values(exclusions.start_pulse_ms),
                "endPulse": _parse_exclusion_values(exclusions.end_pulse_ms),
                "filtfs": frequencies,
            },
            do_compression=False,
        )

        matlab_cmd = (
            "addpath('{scripts}'); "
            "matlab_filter_trace_from_mat('{input}','{repo}','{output}');"
        ).format(
            scripts=str(bridge_script.parent).replace("\\", "/"),
            input=str(input_path).replace("\\", "/"),
            repo=str(minis_repo_path).replace("\\", "/"),
            output=str(output_path).replace("\\", "/"),
        )
        _run_matlab_batch(matlab_executable, matlab_cmd, project_root)

        payload = loadmat(output_path)
    return np.asarray(payload["filtered"], dtype=float).reshape(-1)


def matlab_load_and_filter_abf(
    abf_path: str | Path,
    settings: FilterSettings,
    minis_repo: str | Path | None = None,
    matlab_executable: str = "matlab",
) -> tuple[np.ndarray, np.ndarray, float, int]:
    """Load an ABF with MATLAB `loadABF.m` and filter it with `filterMinis.m`.

    Use this for strict MATLAB parity. On the reference ABF, filtering a
    Python/pyabf-loaded trace through MATLAB still leaves small source-trace
    differences that can flip borderline events.
    """
    minis_repo_path = Path(minis_repo) if minis_repo is not None else _default_minis_repo()
    source_code = minis_repo_path / "source_code" / "loadABF.m"
    if not source_code.exists():
        raise FileNotFoundError(f"MATLAB minis repo not found or missing loadABF.m: {source_code}")

    project_root = Path(__file__).resolve().parents[2]
    bridge_script = project_root / "scripts" / "matlab_load_filter_trace_from_abf.m"
    if not bridge_script.exists():
        raise FileNotFoundError(f"MATLAB ABF load/filter bridge script is missing: {bridge_script}")

    frequencies = ", ".join(str(value).rstrip("0").rstrip(".") for value in parse_stopband_frequencies(settings.stopband_frequencies_hz))
    with tempfile.TemporaryDirectory(prefix="minis_matlab_load_filter_") as temp_dir:
        output_path = Path(temp_dir) / "output.mat"
        matlab_cmd = (
            "addpath('{scripts}'); "
            "matlab_load_filter_trace_from_abf('{abf}','{repo}','{output}','{filtfs}');"
        ).format(
            scripts=str(bridge_script.parent).replace("\\", "/"),
            abf=str(Path(abf_path)).replace("\\", "/"),
            repo=str(minis_repo_path).replace("\\", "/"),
            output=str(output_path).replace("\\", "/"),
            filtfs=frequencies,
        )
        _run_matlab_batch(matlab_executable, matlab_cmd, project_root)
        payload = loadmat(output_path)

    raw_trace = np.asarray(payload["trace"], dtype=float).reshape(-1)
    filtered = np.asarray(payload["filtered"], dtype=float).reshape(-1)
    sample_interval_ms = float(np.asarray(payload["dt"]).reshape(-1)[0])
    sweep_count = int(np.asarray(payload["numSweeps"]).reshape(-1)[0])
    return raw_trace, filtered, sample_interval_ms, sweep_count
