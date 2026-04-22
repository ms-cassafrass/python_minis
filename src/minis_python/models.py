from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np


@dataclass(slots=True)
class Event:
    peak_index: int
    peak_time_ms: float
    peak_value: float
    baseline_start_index: int
    baseline_start_time_ms: float
    baseline_index: int
    baseline_time_ms: float
    baseline_end_index: int
    baseline_end_time_ms: float
    baseline_value: float
    amplitude: float
    rise_time_ms: float = 0.0
    rt_interval_ms: float = 0.0
    rt_low_time_ms: float = 0.0
    rt_mid_time_ms: float = 0.0
    rt_high_time_ms: float = 0.0
    rt_low_index: int = 0
    rt_mid_index: int = 0
    rt_high_index: int = 0
    rt_low_value: float = 0.0
    rt_mid_value: float = 0.0
    rt_high_value: float = 0.0
    decay_ms: float = 0.0
    element_rise_length_samples: int = 0
    rt_interval_label: str = "10-90%"


@dataclass(slots=True)
class DetectionSettings:
    max_time_to_peak_ms: float = 10.0
    baseline_duration_ms: float = 2.0
    peak_integration_period_ms: float = 2.5
    amplitude_lower_bound: float = 0.02
    amplitude_upper_bound: float = 10.0
    smooth_window_ms: float = 1.5
    rt_interval_label: str = "10-90%"
    rise_time_bin_size_ms: float = 0.5
    down_going: bool = False
    voltage_clamp: bool = False


@dataclass(slots=True)
class ExclusionSettings:
    enabled: bool = False
    start_pulse_ms: str = ""
    end_pulse_ms: str = ""
    start_glitch_ms: str = ""
    end_glitch_ms: str = ""

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(slots=True)
class FilterSettings:
    enabled: bool = True
    stopband_frequencies_hz: str = "50, 150"
    bandwidth_hz: float = 1.0
    filter_order: int = 2
    backend: str = "matlab_load_filter"
    matlab_repo_path: str = r"C:\Users\Cassandra\Documents\CODE\minis"
    matlab_executable: str = "matlab"

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(slots=True)
class Recording:
    path: Path
    sample_interval_ms: float
    trace: np.ndarray
    current: np.ndarray
    sweep_count: int
    sweep_sample_count: int | None = None

    @property
    def time_ms(self) -> np.ndarray:
        return np.arange(self.trace.size, dtype=float) * self.sample_interval_ms


@dataclass(slots=True)
class AppState:
    recording: Recording | None = None
    settings: DetectionSettings = field(default_factory=DetectionSettings)
    exclusion_settings: ExclusionSettings = field(default_factory=ExclusionSettings)
    filter_settings: FilterSettings = field(default_factory=FilterSettings)
    events: list[Event] = field(default_factory=list)
    filtered_trace: np.ndarray | None = None
