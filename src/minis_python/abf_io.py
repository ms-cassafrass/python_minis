from __future__ import annotations

from pathlib import Path

import numpy as np
import pyabf

from .models import Recording


def load_recording(path: str | Path) -> Recording:
    abf = pyabf.ABF(str(path))
    voltage = np.asarray(abf.sweepY, dtype=float).copy()
    current = np.asarray(abf.sweepC, dtype=float).copy()
    sweep_count = int(getattr(abf, "sweepCount", 1) or 1)
    return Recording(
        path=Path(abf.abfFilePath),
        sample_interval_ms=float(abf.dataSecPerPoint * 1000.0),
        trace=voltage,
        current=current,
        sweep_count=sweep_count,
    )
