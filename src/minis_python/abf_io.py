from __future__ import annotations

from pathlib import Path

import numpy as np
import pyabf

from .models import Recording


def _channel_index(names: list[str], prefix: str, fallback: int) -> int:
    for index, name in enumerate(names):
        if name.strip().upper().startswith(prefix):
            return index
    return fallback


def _set_sweep(abf: pyabf.ABF, sweep: int, channel: int) -> None:
    try:
        abf.setSweep(sweep, channel=channel)
    except TypeError:
        abf.setSweep(sweep, channel)


def _concatenate_channel(abf: pyabf.ABF, channel: int, sweep_list: list[int]) -> np.ndarray:
    sweeps: list[np.ndarray] = []
    for sweep in sweep_list:
        _set_sweep(abf, sweep, channel)
        sweeps.append(np.asarray(abf.sweepY, dtype=float).copy())
    if not sweeps:
        return np.asarray([], dtype=float)
    return np.concatenate(sweeps)


def load_recording(path: str | Path) -> Recording:
    abf = pyabf.ABF(str(path))
    sweep_count = int(getattr(abf, "sweepCount", 1) or 1)
    sweep_list = list(getattr(abf, "sweepList", range(sweep_count)))
    channel_count = int(getattr(abf, "channelCount", 1) or 1)
    channel_names = [str(name) for name in getattr(abf, "adcNames", [])]
    if len(channel_names) < channel_count:
        channel_names.extend(str(index) for index in range(len(channel_names), channel_count))

    voltage_channel = _channel_index(channel_names, "V", 0)
    current_fallback = 1 if channel_count > 1 else voltage_channel
    current_channel = _channel_index(channel_names, "I", current_fallback)

    voltage = _concatenate_channel(abf, voltage_channel, sweep_list)
    current = _concatenate_channel(abf, current_channel, sweep_list)
    sweep_sample_count = int(voltage.size / sweep_count) if sweep_count and voltage.size else None

    return Recording(
        path=Path(abf.abfFilePath),
        sample_interval_ms=float(abf.dataSecPerPoint * 1000.0),
        trace=voltage,
        current=current,
        sweep_count=sweep_count,
        sweep_sample_count=sweep_sample_count,
    )
