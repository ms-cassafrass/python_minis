from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .batch import BatchResult
from .models import AppState, Event


def export_events_csv(path: str | Path, events: list[Event]) -> None:
    if not events:
        fieldnames = ["peak_index", "peak_time_ms", "peak_value", "baseline_index", "baseline_time_ms", "baseline_value", "amplitude", "rise_time_ms"]
    else:
        fieldnames = list(asdict(events[0]).keys())
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for event in events:
            writer.writerow(asdict(event))


def export_matlab_style_event_log(path: str | Path, events: list[Event], rt_interval_label: str) -> None:
    if rt_interval_label == "20-80%":
        interval_name = "20-80% RT"
        low_label, high_label = "20%", "80%"
    else:
        interval_name = "10-90% RT"
        low_label, high_label = "10%", "90%"

    headers = [
        "Peak potential",
        "Peak Time",
        "Peak Index",
        "Amplitude",
        "Baseline (BL)",
        "BL start time",
        "BL end time",
        "BL start index",
        "BL end index",
        "Rise time (RT) length",
        "RT",
        interval_name,
        f"{low_label} RT time mark",
        "50% RT time mark",
        f"{high_label} RT time mark",
        f"{low_label} RT index",
        "50% RT index",
        f"{high_label} RT index",
        f"{low_label} RT potential",
        "50% RT potential",
        f"{high_label} RT potential",
        "decay time",
    ]

    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(headers)
        for event in events:
            peak_index = event.peak_index + 1
            baseline_start_index = event.baseline_start_index + 1
            baseline_end_index = event.baseline_end_index + 1
            rt_low_index = event.rt_low_index + 1
            rt_mid_index = event.rt_mid_index + 1
            rt_high_index = event.rt_high_index + 1
            writer.writerow(
                [
                    f"{event.peak_value:.14g}",
                    f"{event.peak_time_ms:.14g}",
                    f"{peak_index:.14g}",
                    f"{event.amplitude:.14g}",
                    f"{event.baseline_value:.14g}",
                    f"{event.baseline_start_time_ms:.14g}",
                    f"{event.baseline_end_time_ms:.14g}",
                    f"{baseline_start_index:.14g}",
                    f"{baseline_end_index:.14g}",
                    f"{event.element_rise_length_samples:.14g}",
                    f"{event.rise_time_ms:.14g}",
                    f"{event.rt_interval_ms:.14g}",
                    f"{event.rt_low_time_ms:.14g}",
                    f"{event.rt_mid_time_ms:.14g}",
                    f"{event.rt_high_time_ms:.14g}",
                    f"{rt_low_index:.14g}",
                    f"{rt_mid_index:.14g}",
                    f"{rt_high_index:.14g}",
                    f"{event.rt_low_value:.14g}",
                    f"{event.rt_mid_value:.14g}",
                    f"{event.rt_high_value:.14g}",
                    f"{event.decay_ms:.14g}",
                ]
            )


def save_settings_json(path: str | Path, state: AppState) -> None:
    payload = {
        "detection_settings": asdict(state.settings),
        "exclusion_settings": asdict(state.exclusion_settings),
        "filter_settings": asdict(state.filter_settings),
    }
    with Path(path).open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def load_settings_json(path: str | Path) -> dict[str, dict[str, object]]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return {
        "detection_settings": dict(data.get("detection_settings", {})),
        "exclusion_settings": dict(data.get("exclusion_settings", {})),
        "filter_settings": dict(data.get("filter_settings", {})),
    }


def export_batch_csv(path: str | Path, rows: list[BatchResult]) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "file_name",
                "file_path",
                "sample_interval_ms",
                "sweep_count",
                "event_count",
                "mean_amplitude",
                "median_amplitude",
                "mean_rise_time_ms",
                "median_rise_time_ms",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))
