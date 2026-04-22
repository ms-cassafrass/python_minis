from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path


class MatlabWorkerClient:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process = subprocess.Popen(
            [sys.executable, "-m", "minis_python.matlab_worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    def run_batch(self, matlab_executable: str, matlab_cmd: str, cwd: str | Path) -> None:
        request = {
            "command": "run_batch",
            "matlab_executable": matlab_executable,
            "matlab_cmd": matlab_cmd,
            "cwd": str(cwd),
        }
        response = self._request(request)
        if not response.get("ok"):
            stderr = str(response.get("stderr") or "").strip()
            stdout = str(response.get("stdout") or "").strip()
            details = stderr or stdout or f"MATLAB failed with exit code {response.get('returncode')}"
            raise RuntimeError(details)

    def close(self) -> None:
        if self._process.poll() is not None:
            return
        try:
            self._request({"command": "shutdown"})
        except Exception:
            self._process.terminate()

    def _request(self, request: dict[str, object]) -> dict[str, object]:
        with self._lock:
            if self._process.stdin is None or self._process.stdout is None:
                raise RuntimeError("MATLAB worker is not available.")
            self._process.stdin.write(json.dumps(request) + "\n")
            self._process.stdin.flush()
            line = self._process.stdout.readline()
            if not line:
                stderr = "" if self._process.stderr is None else self._process.stderr.read()
                raise RuntimeError(f"MATLAB worker stopped unexpectedly. {stderr}".strip())
            return dict(json.loads(line))


_GLOBAL_WORKER: MatlabWorkerClient | None = None


def start_global_worker() -> MatlabWorkerClient:
    global _GLOBAL_WORKER
    if _GLOBAL_WORKER is None:
        _GLOBAL_WORKER = MatlabWorkerClient()
    return _GLOBAL_WORKER


def get_global_worker() -> MatlabWorkerClient | None:
    return _GLOBAL_WORKER


def stop_global_worker() -> None:
    global _GLOBAL_WORKER
    if _GLOBAL_WORKER is not None:
        _GLOBAL_WORKER.close()
        _GLOBAL_WORKER = None
