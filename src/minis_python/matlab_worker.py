from __future__ import annotations

import json
import os
import subprocess
import sys


def _clean_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("QT") or key.startswith("QML") or key.startswith("PYSIDE"):
            env.pop(key, None)
    path_parts = [
        part
        for part in env.get("PATH", "").split(os.pathsep)
        if "pyside6" not in part.lower()
    ]
    env["PATH"] = os.pathsep.join(path_parts)
    return env


def main() -> int:
    env = _clean_env()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request = json.loads(line)
        if request.get("command") == "shutdown":
            print(json.dumps({"ok": True}), flush=True)
            return 0
        try:
            result = subprocess.run(
                [request["matlab_executable"], "-batch", request["matlab_cmd"]],
                cwd=request["cwd"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
        except subprocess.CalledProcessError as exc:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "returncode": exc.returncode,
                        "stdout": exc.stdout,
                        "stderr": exc.stderr,
                    }
                ),
                flush=True,
            )
            continue
        print(
            json.dumps(
                {
                    "ok": True,
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                }
            ),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
