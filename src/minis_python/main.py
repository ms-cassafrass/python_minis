from __future__ import annotations

import sys

from .matlab_worker_client import start_global_worker, stop_global_worker


def main() -> int:
    start_global_worker()
    try:
        from .app import run

        return run(sys.argv)
    finally:
        stop_global_worker()


if __name__ == "__main__":
    raise SystemExit(main())
