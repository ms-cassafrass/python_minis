from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtWidgets
import pyqtgraph as pg

from .abf_io import load_recording
from .analysis import AnalysisResult, analyze_events
from .batch import run_batch_detection
from .detector import (
    add_event,
    delete_nearest_event,
    detect_events,
    detect_smoothed_trace,
    nearest_event_index,
    update_baseline,
)
from .export_io import (
    export_batch_csv,
    export_events_csv,
    export_matlab_style_event_log,
    load_settings_json,
    save_settings_json,
)
from .filtering import filter_trace
from .models import AppState


class MinisMainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.state = AppState()
        self.analysis_result: AnalysisResult | None = None
        self._baseline_edit_index: int | None = None
        self._last_directory = Path.cwd()
        self.setWindowTitle("minis Python Port")
        self.resize(1400, 900)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QtWidgets.QWidget()
        self.setCentralWidget(root)
        layout = QtWidgets.QVBoxLayout(root)

        toolbar = QtWidgets.QHBoxLayout()
        layout.addLayout(toolbar)

        load_button = QtWidgets.QPushButton("Load ABF")
        load_button.clicked.connect(self.load_abf)
        toolbar.addWidget(load_button)

        detect_button = QtWidgets.QPushButton("Detect Events")
        detect_button.clicked.connect(self.run_detection)
        toolbar.addWidget(detect_button)

        analyze_button = QtWidgets.QPushButton("Analyze Events")
        analyze_button.clicked.connect(self.analyze_current_events)
        toolbar.addWidget(analyze_button)

        batch_button = QtWidgets.QPushButton("Batch Detect")
        batch_button.clicked.connect(self.run_batch_detection_dialog)
        toolbar.addWidget(batch_button)

        export_button = QtWidgets.QPushButton("Export CSV")
        export_button.clicked.connect(self.export_events)
        toolbar.addWidget(export_button)

        export_matlab_button = QtWidgets.QPushButton("Export MATLAB Log")
        export_matlab_button.clicked.connect(self.export_matlab_log)
        toolbar.addWidget(export_matlab_button)

        save_settings_button = QtWidgets.QPushButton("Save Settings")
        save_settings_button.clicked.connect(self.save_settings)
        toolbar.addWidget(save_settings_button)

        load_settings_button = QtWidgets.QPushButton("Load Settings")
        load_settings_button.clicked.connect(self.load_settings)
        toolbar.addWidget(load_settings_button)

        reset_button = QtWidgets.QPushButton("Clear Events")
        reset_button.clicked.connect(self.clear_events)
        toolbar.addWidget(reset_button)

        toolbar.addStretch(1)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)

        self.amp_lo = QtWidgets.QDoubleSpinBox()
        self.amp_lo.setRange(0.0, 1_000_000.0)
        self.amp_lo.setValue(self.state.settings.amplitude_lower_bound)
        self.amp_lo.setDecimals(4)
        self.amp_lo.valueChanged.connect(self._sync_settings)
        form.addRow("Amplitude Low", self.amp_lo)

        self.amp_hi = QtWidgets.QDoubleSpinBox()
        self.amp_hi.setRange(0.0, 1_000_000.0)
        self.amp_hi.setValue(self.state.settings.amplitude_upper_bound)
        self.amp_hi.setDecimals(4)
        self.amp_hi.valueChanged.connect(self._sync_settings)
        form.addRow("Amplitude High", self.amp_hi)

        self.max_ttp = QtWidgets.QDoubleSpinBox()
        self.max_ttp.setRange(0.1, 1_000.0)
        self.max_ttp.setValue(self.state.settings.max_time_to_peak_ms)
        self.max_ttp.valueChanged.connect(self._sync_settings)
        form.addRow("Max Time To Peak (ms)", self.max_ttp)

        self.baseline_duration = QtWidgets.QDoubleSpinBox()
        self.baseline_duration.setRange(0.1, 1_000.0)
        self.baseline_duration.setValue(self.state.settings.baseline_duration_ms)
        self.baseline_duration.valueChanged.connect(self._sync_settings)
        form.addRow("Baseline Duration (ms)", self.baseline_duration)

        self.integration_period = QtWidgets.QDoubleSpinBox()
        self.integration_period.setRange(0.1, 1_000.0)
        self.integration_period.setValue(self.state.settings.peak_integration_period_ms)
        self.integration_period.valueChanged.connect(self._sync_settings)
        form.addRow("Integration Period (ms)", self.integration_period)

        self.smooth_window = QtWidgets.QDoubleSpinBox()
        self.smooth_window.setRange(0.1, 1_000.0)
        self.smooth_window.setValue(self.state.settings.smooth_window_ms)
        self.smooth_window.valueChanged.connect(self._sync_settings)
        form.addRow("Smooth Window (ms)", self.smooth_window)

        self.rt_interval = QtWidgets.QComboBox()
        self.rt_interval.addItems(["10-90%", "20-80%"])
        self.rt_interval.setCurrentText(self.state.settings.rt_interval_label)
        self.rt_interval.currentTextChanged.connect(self._sync_settings)
        form.addRow("Rise Time Interval", self.rt_interval)

        self.rt_bin_size = QtWidgets.QComboBox()
        self.rt_bin_size.addItems(["0.25", "0.5"])
        self.rt_bin_size.setCurrentText(f"{self.state.settings.rise_time_bin_size_ms:.2f}".rstrip("0").rstrip("."))
        self.rt_bin_size.currentTextChanged.connect(self._sync_settings)
        form.addRow("RT Bin Size (ms)", self.rt_bin_size)

        self.down_going = QtWidgets.QCheckBox("Down-going events")
        self.down_going.toggled.connect(self._sync_settings)
        form.addRow(self.down_going)

        self.voltage_clamp = QtWidgets.QCheckBox("Voltage clamp mode")
        self.voltage_clamp.toggled.connect(self._sync_settings)
        form.addRow(self.voltage_clamp)

        self.filter_enabled = QtWidgets.QCheckBox("Enable stop-band filtering")
        self.filter_enabled.toggled.connect(self._sync_settings)
        form.addRow(self.filter_enabled)

        self.filter_frequencies = QtWidgets.QLineEdit(self.state.filter_settings.stopband_frequencies_hz)
        self.filter_frequencies.editingFinished.connect(self._sync_settings)
        form.addRow("Stop Bands (Hz)", self.filter_frequencies)

        self.filter_bandwidth = QtWidgets.QDoubleSpinBox()
        self.filter_bandwidth.setRange(0.1, 60.0)
        self.filter_bandwidth.setValue(self.state.filter_settings.bandwidth_hz)
        self.filter_bandwidth.valueChanged.connect(self._sync_settings)
        form.addRow("Stop Band Width (Hz)", self.filter_bandwidth)

        self.start_pulse = QtWidgets.QLineEdit(self.state.exclusion_settings.start_pulse_ms)
        self.start_pulse.editingFinished.connect(self._sync_settings)
        form.addRow("Start Pulse (ms)", self.start_pulse)

        self.end_pulse = QtWidgets.QLineEdit(self.state.exclusion_settings.end_pulse_ms)
        self.end_pulse.editingFinished.connect(self._sync_settings)
        form.addRow("End Pulse (ms)", self.end_pulse)

        self.start_glitch = QtWidgets.QLineEdit(self.state.exclusion_settings.start_glitch_ms)
        self.start_glitch.editingFinished.connect(self._sync_settings)
        form.addRow("Start Glitch (ms)", self.start_glitch)

        self.end_glitch = QtWidgets.QLineEdit(self.state.exclusion_settings.end_glitch_ms)
        self.end_glitch.editingFinished.connect(self._sync_settings)
        form.addRow("End Glitch (ms)", self.end_glitch)

        plots_splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        layout.addWidget(plots_splitter, stretch=1)

        self.plot = pg.PlotWidget(background="w")
        self.plot.showGrid(x=True, y=True, alpha=0.2)
        self.plot.setLabel("bottom", "Time", units="ms")
        self.plot.setLabel("left", "Signal")
        self.plot.scene().sigMouseClicked.connect(self.on_plot_clicked)
        plots_splitter.addWidget(self.plot)

        self.trace_curve = self.plot.plot(pen=pg.mkPen(color=(30, 30, 30), width=1))
        self.event_scatter = pg.ScatterPlotItem(size=8, brush=pg.mkBrush(220, 0, 0), pen=pg.mkPen(None))
        self.baseline_scatter = pg.ScatterPlotItem(size=7, brush=pg.mkBrush(0, 90, 220), pen=pg.mkPen(None))
        self.plot.addItem(self.event_scatter)
        self.plot.addItem(self.baseline_scatter)

        analysis_widget = QtWidgets.QWidget()
        analysis_layout = QtWidgets.QVBoxLayout(analysis_widget)
        plots_splitter.addWidget(analysis_widget)

        self.analysis_stats = QtWidgets.QTableWidget(0, 2)
        self.analysis_stats.setHorizontalHeaderLabels(["Metric", "Value"])
        self.analysis_stats.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.analysis_stats.verticalHeader().setVisible(False)
        self.analysis_stats.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        analysis_layout.addWidget(self.analysis_stats)

        analysis_plots = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        analysis_layout.addWidget(analysis_plots, stretch=1)

        self.waveform_plot = pg.PlotWidget(background="w")
        self.waveform_plot.showGrid(x=True, y=True, alpha=0.2)
        self.waveform_plot.setLabel("bottom", "Time", units="ms")
        self.waveform_plot.setLabel("left", "Amplitude")
        self.waveform_curve = self.waveform_plot.plot(pen=pg.mkPen(color=(200, 80, 20), width=2))
        analysis_plots.addWidget(self.waveform_plot)

        self.rise_hist_plot = pg.PlotWidget(background="w")
        self.rise_hist_plot.showGrid(x=True, y=True, alpha=0.2)
        self.rise_hist_plot.setLabel("bottom", "Rise Time", units="ms")
        self.rise_hist_plot.setLabel("left", "Count")
        self.rise_hist_bars = pg.BarGraphItem(x=[], height=[], width=0.2, brush=pg.mkBrush(80, 120, 220))
        self.rise_hist_plot.addItem(self.rise_hist_bars)
        analysis_plots.addWidget(self.rise_hist_plot)

        plots_splitter.setSizes([650, 300])

        self.status = QtWidgets.QLabel("Load an ABF file to begin.")
        layout.addWidget(self.status)

        self.help_label = QtWidgets.QLabel(
            "Left-click adds an event using the smoothed working trace. Left-click near a baseline marker arms baseline editing. "
            "Right-click deletes the nearest event. Select a table row to center the plot."
        )
        self.help_label.setWordWrap(True)
        layout.addWidget(self.help_label)

        self.event_table = QtWidgets.QTableWidget(0, 5)
        self.event_table.setHorizontalHeaderLabels(["#", "Peak ms", "Amplitude", "Baseline ms", "RT interval ms"])
        self.event_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.event_table.itemSelectionChanged.connect(self.center_on_selected_event)
        layout.addWidget(self.event_table, stretch=0)

    def _sync_settings(self) -> None:
        settings = self.state.settings
        settings.amplitude_lower_bound = self.amp_lo.value()
        settings.amplitude_upper_bound = self.amp_hi.value()
        settings.max_time_to_peak_ms = self.max_ttp.value()
        settings.baseline_duration_ms = self.baseline_duration.value()
        settings.peak_integration_period_ms = self.integration_period.value()
        settings.smooth_window_ms = self.smooth_window.value()
        settings.rt_interval_label = self.rt_interval.currentText()
        settings.rise_time_bin_size_ms = float(self.rt_bin_size.currentText())
        settings.down_going = self.down_going.isChecked()
        settings.voltage_clamp = self.voltage_clamp.isChecked()
        exclusion_settings = self.state.exclusion_settings
        exclusion_settings.start_pulse_ms = self.start_pulse.text().strip()
        exclusion_settings.end_pulse_ms = self.end_pulse.text().strip()
        exclusion_settings.start_glitch_ms = self.start_glitch.text().strip()
        exclusion_settings.end_glitch_ms = self.end_glitch.text().strip()
        filter_settings = self.state.filter_settings
        filter_settings.enabled = self.filter_enabled.isChecked()
        filter_settings.stopband_frequencies_hz = self.filter_frequencies.text().strip()
        filter_settings.bandwidth_hz = self.filter_bandwidth.value()

    def load_abf(self) -> None:
        selected, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Open ABF File",
            str(self._last_directory),
            "ABF Files (*.abf)",
        )
        if not selected:
            return
        self._last_directory = Path(selected).parent
        self.state.recording = load_recording(selected)
        self.state.events = []
        self.state.filtered_trace = None
        self.analysis_result = None
        self._baseline_edit_index = None
        self._refresh_plot()
        self._refresh_table()
        self._refresh_analysis()
        self.status.setText(f"Loaded {self.state.recording.path.name}")

    def run_detection(self) -> None:
        if self.state.recording is None:
            QtWidgets.QMessageBox.warning(self, "No Recording", "Load an ABF file first.")
            return
        self._sync_settings()
        source_trace = self._source_trace()
        self.state.filtered_trace = self._filtered_trace(source_trace)
        self.state.events = detect_events(
            self.state.recording,
            self.state.settings,
            self.state.exclusion_settings,
            trace_override=self.state.filtered_trace,
        )
        self.analysis_result = analyze_events(
            self.state.recording,
            self.state.events,
            self.state.settings,
            self.state.exclusion_settings,
            trace_override=self._display_trace(),
        )
        self._baseline_edit_index = None
        self._refresh_plot()
        self._refresh_table()
        self._refresh_analysis()
        self.status.setText(f"Detected {len(self.state.events)} events.")

    def clear_events(self) -> None:
        self.state.events = []
        self.analysis_result = None
        self._baseline_edit_index = None
        self._refresh_plot()
        self._refresh_table()
        self._refresh_analysis()
        self.status.setText("Cleared events.")

    def analyze_current_events(self) -> None:
        if self.state.recording is None:
            QtWidgets.QMessageBox.warning(self, "No Recording", "Load an ABF file first.")
            return
        self.analysis_result = analyze_events(
            self.state.recording,
            self.state.events,
            self.state.settings,
            self.state.exclusion_settings,
            trace_override=self._display_trace(),
        )
        self._refresh_analysis()
        if self.analysis_result is None:
            self.status.setText("No analysis available. Detect events first or add events manually.")
        else:
            self.status.setText("Updated waveform and rise-time analysis.")

    def run_batch_detection_dialog(self) -> None:
        selected, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            "Choose ABF Files For Batch Detection",
            str(self._last_directory),
            "ABF Files (*.abf)",
        )
        if not selected:
            return
        self._sync_settings()
        rows = run_batch_detection(selected, self.state.settings, self.state.exclusion_settings, self.state.filter_settings)
        save_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Save Batch Summary CSV",
            str(Path(selected[0]).parent / "batch_detection_summary.csv"),
            "CSV Files (*.csv)",
        )
        if not save_path:
            return
        export_batch_csv(save_path, rows)
        self._last_directory = Path(save_path).parent
        self.status.setText(f"Batch detection complete for {len(rows)} files.")

    def export_events(self) -> None:
        if not self.state.events:
            QtWidgets.QMessageBox.information(self, "No Events", "There are no events to export.")
            return
        selected, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export Event CSV",
            str(self._last_directory / "events.csv"),
            "CSV Files (*.csv)",
        )
        if not selected:
            return
        export_events_csv(selected, self.state.events)
        self._last_directory = Path(selected).parent
        self.status.setText(f"Exported {len(self.state.events)} events to {Path(selected).name}.")

    def export_matlab_log(self) -> None:
        if not self.state.events:
            QtWidgets.QMessageBox.information(self, "No Events", "There are no events to export.")
            return
        selected, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export MATLAB-style Event Log",
            str(self._last_directory / "event_log.txt"),
            "Text Files (*.txt)",
        )
        if not selected:
            return
        export_matlab_style_event_log(selected, self.state.events, self.state.settings.rt_interval_label)
        self._last_directory = Path(selected).parent
        self.status.setText(f"Exported MATLAB-style event log to {Path(selected).name}.")

    def save_settings(self) -> None:
        selected, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Save Settings",
            str(self._last_directory / "minis_settings.json"),
            "JSON Files (*.json)",
        )
        if not selected:
            return
        self._sync_settings()
        save_settings_json(selected, self.state)
        self._last_directory = Path(selected).parent
        self.status.setText(f"Saved settings to {Path(selected).name}.")

    def load_settings(self) -> None:
        selected, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Load Settings",
            str(self._last_directory),
            "JSON Files (*.json)",
        )
        if not selected:
            return
        payload = load_settings_json(selected)
        for key, value in payload["detection_settings"].items():
            if hasattr(self.state.settings, key):
                setattr(self.state.settings, key, value)
        for key, value in payload["exclusion_settings"].items():
            if hasattr(self.state.exclusion_settings, key):
                setattr(self.state.exclusion_settings, key, value)
        for key, value in payload["filter_settings"].items():
            if hasattr(self.state.filter_settings, key):
                setattr(self.state.filter_settings, key, value)
        self._apply_state_to_form()
        self._last_directory = Path(selected).parent
        self.status.setText(f"Loaded settings from {Path(selected).name}.")

    def on_plot_clicked(self, mouse_event: object) -> None:
        if self.state.recording is None:
            return
        if mouse_event.button() not in (QtCore.Qt.LeftButton, QtCore.Qt.RightButton):
            return
        plot_point = self.plot.getPlotItem().vb.mapSceneToView(mouse_event.scenePos())
        peak_index = int(round(plot_point.x() / self.state.recording.sample_interval_ms))
        peak_index = max(0, min(peak_index, self.state.recording.trace.size - 1))

        if mouse_event.button() == QtCore.Qt.RightButton:
            self.state.events = delete_nearest_event(self.state.events, peak_index)
            self._baseline_edit_index = None
            self.status.setText(f"Deleted nearest event near {plot_point.x():.2f} ms.")
        else:
            event_index = nearest_event_index(self.state.events, peak_index)
            if self._baseline_edit_index is not None:
                self.state.events = update_baseline(
                    self.state.recording,
                    self.state.settings,
                    self.state.events,
                    self._baseline_edit_index,
                    peak_index,
                    trace_override=self._display_trace(),
                )
                self.status.setText("Updated event baseline.")
                self._baseline_edit_index = None
            elif event_index is not None and abs(self.state.events[event_index].baseline_index - peak_index) <= self._baseline_pick_tolerance():
                self._baseline_edit_index = event_index
                self.status.setText("Baseline edit armed. Left-click the new baseline location.")
            else:
                self.state.events = add_event(
                    self.state.recording,
                    self.state.settings,
                    self.state.events,
                    peak_index,
                    trace_override=self._display_trace(),
                )
                self.status.setText(f"Added event near {plot_point.x():.2f} ms.")

        self._refresh_plot()
        self._refresh_table()
        self.analysis_result = analyze_events(
            self.state.recording,
            self.state.events,
            self.state.settings,
            self.state.exclusion_settings,
            trace_override=self._display_trace(),
        )
        self._refresh_analysis()

    def _refresh_plot(self) -> None:
        if self.state.recording is None:
            self.trace_curve.setData([], [])
            self.event_scatter.setData([], [])
            self.baseline_scatter.setData([], [])
            return
        recording = self.state.recording
        signal = self._display_trace()
        self.trace_curve.setData(recording.time_ms, signal)

        event_points = [{"pos": (event.peak_time_ms, event.peak_value)} for event in self.state.events]
        baseline_points = [{"pos": (event.baseline_time_ms, event.baseline_value)} for event in self.state.events]
        self.event_scatter.setData(event_points)
        self.baseline_scatter.setData(baseline_points)

    def _refresh_table(self) -> None:
        self.event_table.setRowCount(len(self.state.events))
        for row, event in enumerate(self.state.events):
            values = [
                str(row + 1),
                f"{event.peak_time_ms:.3f}",
                f"{event.amplitude:.4f}",
                f"{event.baseline_time_ms:.3f}",
                f"{event.rt_interval_ms:.3f}",
            ]
            for column, value in enumerate(values):
                self.event_table.setItem(row, column, QtWidgets.QTableWidgetItem(value))

    def _refresh_analysis(self) -> None:
        if self.analysis_result is None:
            self.waveform_curve.setData([], [])
            self.rise_hist_plot.clear()
            self.rise_hist_bars = pg.BarGraphItem(x=[], height=[], width=0.2, brush=pg.mkBrush(80, 120, 220))
            self.rise_hist_plot.addItem(self.rise_hist_bars)
            self.analysis_stats.setRowCount(0)
            return

        self.waveform_curve.setData(
            self.analysis_result.average_time_ms,
            self.analysis_result.average_waveform,
        )

        centers = (
            self.analysis_result.rise_time_hist_edges[:-1]
            + self.analysis_result.rise_time_hist_edges[1:]
        ) / 2.0
        widths = np.diff(self.analysis_result.rise_time_hist_edges)
        self.rise_hist_plot.clear()
        self.rise_hist_bars = pg.BarGraphItem(
            x=centers,
            height=self.analysis_result.rise_time_hist_counts,
            width=widths * 0.9,
            brush=pg.mkBrush(80, 120, 220),
        )
        self.rise_hist_plot.addItem(self.rise_hist_bars)

        rows = [
            ("Event Count", str(self.analysis_result.event_count)),
            ("Mean Amplitude", f"{self.analysis_result.mean_amplitude:.4f}"),
            ("Median Amplitude", f"{self.analysis_result.median_amplitude:.4f}"),
            ("Mean Rise Time (ms)", f"{self.analysis_result.mean_rise_time_ms:.4f}"),
            ("Median Rise Time (ms)", f"{self.analysis_result.median_rise_time_ms:.4f}"),
            ("Average Tau (ms)", f"{self.analysis_result.average_tau_ms:.4f}"),
        ]
        self.analysis_stats.setRowCount(len(rows))
        for row_index, (label, value) in enumerate(rows):
            self.analysis_stats.setItem(row_index, 0, QtWidgets.QTableWidgetItem(label))
            self.analysis_stats.setItem(row_index, 1, QtWidgets.QTableWidgetItem(value))

    def center_on_selected_event(self) -> None:
        row = self.event_table.currentRow()
        if row < 0 or row >= len(self.state.events) or self.state.recording is None:
            return
        event = self.state.events[row]
        half_window_ms = min(100.0, max(20.0, 25.0 * self.state.settings.max_time_to_peak_ms))
        self.plot.setXRange(max(0.0, event.peak_time_ms - half_window_ms), event.peak_time_ms + half_window_ms, padding=0)

    def _source_trace(self) -> np.ndarray:
        assert self.state.recording is not None
        return self.state.recording.current if self.state.settings.voltage_clamp else self.state.recording.trace

    def _filtered_trace(self, source_trace: np.ndarray | None = None) -> np.ndarray:
        assert self.state.recording is not None
        if source_trace is None:
            source_trace = self._source_trace()
        if self.state.filter_settings.enabled:
            return filter_trace(
                self.state.recording,
                source_trace,
                self.state.filter_settings,
                self.state.exclusion_settings,
            )
        return source_trace

    def _display_trace(self) -> np.ndarray:
        assert self.state.recording is not None
        filtered = self._filtered_trace()
        return detect_smoothed_trace(self.state.recording, self.state.settings, trace_override=filtered)

    def _baseline_pick_tolerance(self) -> int:
        if self.state.recording is None:
            return 10
        return max(5, int(round(2.0 / self.state.recording.sample_interval_ms)))

    def _apply_state_to_form(self) -> None:
        self.amp_lo.setValue(self.state.settings.amplitude_lower_bound)
        self.amp_hi.setValue(self.state.settings.amplitude_upper_bound)
        self.max_ttp.setValue(self.state.settings.max_time_to_peak_ms)
        self.baseline_duration.setValue(self.state.settings.baseline_duration_ms)
        self.integration_period.setValue(self.state.settings.peak_integration_period_ms)
        self.smooth_window.setValue(self.state.settings.smooth_window_ms)
        self.rt_interval.setCurrentText(self.state.settings.rt_interval_label)
        self.rt_bin_size.setCurrentText(f"{self.state.settings.rise_time_bin_size_ms:.2f}".rstrip("0").rstrip("."))
        self.down_going.setChecked(self.state.settings.down_going)
        self.voltage_clamp.setChecked(self.state.settings.voltage_clamp)
        self.start_pulse.setText(self.state.exclusion_settings.start_pulse_ms)
        self.end_pulse.setText(self.state.exclusion_settings.end_pulse_ms)
        self.start_glitch.setText(self.state.exclusion_settings.start_glitch_ms)
        self.end_glitch.setText(self.state.exclusion_settings.end_glitch_ms)
        self.filter_enabled.setChecked(self.state.filter_settings.enabled)
        self.filter_frequencies.setText(self.state.filter_settings.stopband_frequencies_hz)
        self.filter_bandwidth.setValue(self.state.filter_settings.bandwidth_hz)


def run(argv: list[str]) -> int:
    app = QtWidgets.QApplication(argv)
    pg.setConfigOptions(antialias=True)
    window = MinisMainWindow()
    window.show()
    return app.exec()
