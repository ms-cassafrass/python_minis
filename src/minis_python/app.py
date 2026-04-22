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
from .matlab_filtering import matlab_filter_trace, matlab_load_and_filter_abf
from .models import AppState, Recording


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

        analyze_button = QtWidgets.QPushButton("Event Analysis")
        analyze_button.setIcon(self.style().standardIcon(QtWidgets.QStyle.SP_BrowserReload))
        analyze_button.setToolTip("Refresh event analysis after manual edits or analysis setting changes.")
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

        self.settings_toggle = QtWidgets.QToolButton()
        self.settings_toggle.setText("Settings")
        self.settings_toggle.setCheckable(True)
        self.settings_toggle.setChecked(True)
        self.settings_toggle.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.settings_toggle.setArrowType(QtCore.Qt.DownArrow)
        self.settings_toggle.toggled.connect(self._toggle_settings_panel)
        layout.addWidget(self.settings_toggle, stretch=0)

        self.settings_panel = QtWidgets.QWidget()
        settings_panel = self.settings_panel
        settings_grid = QtWidgets.QGridLayout(settings_panel)
        settings_grid.setContentsMargins(0, 0, 0, 0)
        settings_grid.setHorizontalSpacing(12)
        settings_grid.setVerticalSpacing(4)
        layout.addWidget(settings_panel, stretch=0)

        detection_group = QtWidgets.QGroupBox("Event Detection")
        detection_form = QtWidgets.QFormLayout(detection_group)
        detection_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldsStayAtSizeHint)
        detection_form.setFormAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        detection_form.setVerticalSpacing(4)
        settings_grid.addWidget(detection_group, 0, 0)

        filtering_group = QtWidgets.QGroupBox("Filtering and MATLAB Backend")
        self.filtering_group = filtering_group
        filtering_group.setCheckable(True)
        filtering_group.setChecked(self.state.filter_settings.enabled)
        filtering_group.toggled.connect(self._sync_settings)
        filtering_form = QtWidgets.QFormLayout(filtering_group)
        filtering_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldsStayAtSizeHint)
        filtering_form.setFormAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        filtering_form.setVerticalSpacing(4)
        settings_grid.addWidget(filtering_group, 0, 1)

        exclusion_group = QtWidgets.QGroupBox("Excluded Time Windows")
        self.exclusion_group = exclusion_group
        exclusion_group.setCheckable(True)
        exclusion_group.setChecked(self.state.exclusion_settings.enabled)
        exclusion_group.toggled.connect(self._sync_settings)
        exclusion_form = QtWidgets.QFormLayout(exclusion_group)
        exclusion_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldsStayAtSizeHint)
        exclusion_form.setFormAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        exclusion_form.setVerticalSpacing(4)
        settings_grid.addWidget(exclusion_group, 0, 2)
        settings_grid.setColumnStretch(0, 0)
        settings_grid.setColumnStretch(1, 0)
        settings_grid.setColumnStretch(2, 0)
        settings_grid.setColumnStretch(3, 1)

        self.amp_lo = QtWidgets.QDoubleSpinBox()
        self.amp_lo.setRange(0.0, 1_000_000.0)
        self.amp_lo.setValue(self.state.settings.amplitude_lower_bound)
        self.amp_lo.setDecimals(4)
        self.amp_lo.setToolTip("Minimum event amplitude required for acceptance. Events below this threshold are rejected.")
        self.amp_lo.valueChanged.connect(self._sync_settings)
        detection_form.addRow("Amplitude Low", self.amp_lo)

        self.amp_hi = QtWidgets.QDoubleSpinBox()
        self.amp_hi.setRange(0.0, 1_000_000.0)
        self.amp_hi.setValue(self.state.settings.amplitude_upper_bound)
        self.amp_hi.setDecimals(4)
        self.amp_hi.setToolTip("Maximum event amplitude allowed. Events above this value are rejected.")
        self.amp_hi.valueChanged.connect(self._sync_settings)
        detection_form.addRow("Amplitude High", self.amp_hi)

        self.max_ttp = QtWidgets.QDoubleSpinBox()
        self.max_ttp.setRange(0.1, 1_000.0)
        self.max_ttp.setValue(self.state.settings.max_time_to_peak_ms)
        self.max_ttp.setToolTip("Search-window length before each candidate peak for finding the trough, baseline, and rise.")
        self.max_ttp.valueChanged.connect(self._sync_settings)
        detection_form.addRow("Max Time To Peak (ms)", self.max_ttp)

        self.baseline_duration = QtWidgets.QDoubleSpinBox()
        self.baseline_duration.setRange(0.1, 1_000.0)
        self.baseline_duration.setValue(self.state.settings.baseline_duration_ms)
        self.baseline_duration.setToolTip("Duration of the baseline segment used to estimate each event baseline.")
        self.baseline_duration.valueChanged.connect(self._sync_settings)
        detection_form.addRow("Baseline Duration (ms)", self.baseline_duration)

        self.integration_period = QtWidgets.QDoubleSpinBox()
        self.integration_period.setRange(0.1, 1_000.0)
        self.integration_period.setValue(self.state.settings.peak_integration_period_ms)
        self.integration_period.setToolTip("Refractory/integration period for suppressing nearby candidate peaks.")
        self.integration_period.valueChanged.connect(self._sync_settings)
        detection_form.addRow("Integration Period (ms)", self.integration_period)

        self.smooth_window = QtWidgets.QDoubleSpinBox()
        self.smooth_window.setRange(0.1, 1_000.0)
        self.smooth_window.setValue(self.state.settings.smooth_window_ms)
        self.smooth_window.setToolTip("Gaussian smoothing window used before finding candidate event peaks.")
        self.smooth_window.valueChanged.connect(self._sync_settings)
        detection_form.addRow("Smooth Window (ms)", self.smooth_window)

        self.rt_interval = QtWidgets.QComboBox()
        self.rt_interval.addItems(["10-90%", "20-80%"])
        self.rt_interval.setCurrentText(self.state.settings.rt_interval_label)
        self.rt_interval.setToolTip("Rise-time interval reported for each event.")
        self.rt_interval.currentTextChanged.connect(self._sync_settings)
        detection_form.addRow("Rise Time Interval", self.rt_interval)

        self.rt_bin_size = QtWidgets.QComboBox()
        self.rt_bin_size.addItems(["0.25", "0.5"])
        self.rt_bin_size.setCurrentText(f"{self.state.settings.rise_time_bin_size_ms:.2f}".rstrip("0").rstrip("."))
        self.rt_bin_size.setToolTip("Bin width used in the rise-time histogram.")
        self.rt_bin_size.currentTextChanged.connect(self._sync_settings)
        detection_form.addRow("RT Bin Size (ms)", self.rt_bin_size)

        self.down_going = QtWidgets.QCheckBox("Down-going events")
        self.down_going.setToolTip("Invert the working signal before detection for downward events.")
        self.down_going.toggled.connect(self._sync_settings)
        detection_form.addRow(self.down_going)

        self.voltage_clamp = QtWidgets.QCheckBox("Voltage clamp mode")
        self.voltage_clamp.setToolTip("Use the current channel rather than the default voltage trace when using native loading.")
        self.voltage_clamp.toggled.connect(self._sync_settings)
        detection_form.addRow(self.voltage_clamp)

        self.filter_frequencies = QtWidgets.QLineEdit(self.state.filter_settings.stopband_frequencies_hz)
        self.filter_frequencies.setToolTip("Comma-separated noise frequencies to remove, for example 50, 150.")
        self.filter_frequencies.editingFinished.connect(self._sync_settings)
        filtering_form.addRow("Stop Bands (Hz)", self.filter_frequencies)

        self.filter_bandwidth = QtWidgets.QDoubleSpinBox()
        self.filter_bandwidth.setRange(0.1, 60.0)
        self.filter_bandwidth.setValue(self.state.filter_settings.bandwidth_hz)
        self.filter_bandwidth.setToolTip("Native Python stop-band width. MATLAB filterMinis uses the MATLAB reference width.")
        self.filter_bandwidth.valueChanged.connect(self._sync_settings)
        filtering_form.addRow("Stop Band Width (Hz)", self.filter_bandwidth)

        self.filter_backend = QtWidgets.QComboBox()
        self.filter_backend.addItem("Native Python", "native")
        self.filter_backend.addItem("MATLAB filterMinis on Python trace", "matlab_filter")
        self.filter_backend.addItem("MATLAB loadABF + filterMinis", "matlab_load_filter")
        self.filter_backend.setToolTip("Choose the preprocessing backend. MATLAB loadABF + filterMinis is the strict parity path.")
        self.filter_backend.currentIndexChanged.connect(self._sync_settings)
        filtering_form.addRow("Filter Backend", self.filter_backend)

        self.matlab_repo_path = QtWidgets.QLineEdit(self.state.filter_settings.matlab_repo_path)
        self.matlab_repo_path.setToolTip("Path to the reference MATLAB minis repository containing source_code.")
        self.matlab_repo_path.editingFinished.connect(self._sync_settings)
        filtering_form.addRow("MATLAB minis Repo", self.matlab_repo_path)

        self.matlab_executable = QtWidgets.QLineEdit(self.state.filter_settings.matlab_executable)
        self.matlab_executable.setToolTip("MATLAB executable or full path used for MATLAB-backed preprocessing.")
        self.matlab_executable.editingFinished.connect(self._sync_settings)
        filtering_form.addRow("MATLAB Executable", self.matlab_executable)

        self.start_pulse = QtWidgets.QLineEdit(self.state.exclusion_settings.start_pulse_ms)
        self.start_pulse.setToolTip("Pulse-window start times in ms. These regions are excluded from filtering/detection where supported.")
        self.start_pulse.editingFinished.connect(self._sync_settings)
        exclusion_form.addRow("Start Pulse (ms)", self.start_pulse)

        self.end_pulse = QtWidgets.QLineEdit(self.state.exclusion_settings.end_pulse_ms)
        self.end_pulse.setToolTip("Pulse-window end times in ms, paired with Start Pulse values.")
        self.end_pulse.editingFinished.connect(self._sync_settings)
        exclusion_form.addRow("End Pulse (ms)", self.end_pulse)

        self.start_glitch = QtWidgets.QLineEdit(self.state.exclusion_settings.start_glitch_ms)
        self.start_glitch.setToolTip("Glitch-window start times in ms to exclude from event detection.")
        self.start_glitch.editingFinished.connect(self._sync_settings)
        exclusion_form.addRow("Start Glitch (ms)", self.start_glitch)

        self.end_glitch = QtWidgets.QLineEdit(self.state.exclusion_settings.end_glitch_ms)
        self.end_glitch.setToolTip("Glitch-window end times in ms, paired with Start Glitch values.")
        self.end_glitch.editingFinished.connect(self._sync_settings)
        exclusion_form.addRow("End Glitch (ms)", self.end_glitch)

        results_splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        layout.addWidget(results_splitter, stretch=1)

        plots_splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        results_splitter.addWidget(plots_splitter)

        self.plot = pg.PlotWidget(background="w")
        self.plot.setMinimumHeight(280)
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

        analysis_group = QtWidgets.QGroupBox("Analysis")
        analysis_layout = QtWidgets.QHBoxLayout(analysis_group)
        analysis_layout.setContentsMargins(8, 10, 8, 8)
        plots_splitter.addWidget(analysis_group)

        analysis_plots = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        analysis_layout.addWidget(analysis_plots, stretch=1)

        self.waveform_plot = pg.PlotWidget(background="w")
        self.waveform_plot.setMinimumHeight(150)
        self.waveform_plot.showGrid(x=True, y=True, alpha=0.2)
        self.waveform_plot.setLabel("bottom", "Time", units="ms")
        self.waveform_plot.setLabel("left", "Amplitude")
        self.waveform_curve = self.waveform_plot.plot(pen=pg.mkPen(color=(200, 80, 20), width=2))
        analysis_plots.addWidget(self.waveform_plot)

        self.rise_hist_plot = pg.PlotWidget(background="w")
        self.rise_hist_plot.setMinimumHeight(150)
        self.rise_hist_plot.showGrid(x=True, y=True, alpha=0.2)
        self.rise_hist_plot.setLabel("bottom", "Rise Time", units="ms")
        self.rise_hist_plot.setLabel("left", "Count")
        self.rise_hist_bars = pg.BarGraphItem(x=[], height=[], width=0.2, brush=pg.mkBrush(80, 120, 220))
        self.rise_hist_plot.addItem(self.rise_hist_bars)
        analysis_plots.addWidget(self.rise_hist_plot)
        analysis_plots.setSizes([520, 520])

        self.analysis_stats = QtWidgets.QTableWidget(0, 2)
        self.analysis_stats.setFixedWidth(300)
        self.analysis_stats.setHorizontalHeaderLabels(["Metric", "Value"])
        self.analysis_stats.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.analysis_stats.verticalHeader().setVisible(False)
        self.analysis_stats.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        analysis_layout.addWidget(self.analysis_stats, stretch=0)

        plots_splitter.setSizes([720, 260])

        event_panel = QtWidgets.QWidget()
        event_panel_layout = QtWidgets.QVBoxLayout(event_panel)
        event_panel_layout.setContentsMargins(0, 0, 0, 0)
        results_splitter.addWidget(event_panel)

        self.status = QtWidgets.QLabel("Load an ABF file to begin.")
        event_panel_layout.addWidget(self.status)

        self.help_label = QtWidgets.QLabel(
            "Left-click adds an event using the smoothed working trace. Left-click near a baseline marker arms baseline editing. "
            "Right-click deletes the nearest event. Select a table row to center the plot."
        )
        self.help_label.setWordWrap(True)
        event_panel_layout.addWidget(self.help_label)

        event_group = QtWidgets.QGroupBox("Detected Events")
        event_layout = QtWidgets.QVBoxLayout(event_group)
        event_layout.setContentsMargins(8, 10, 8, 8)
        self.event_table = QtWidgets.QTableWidget(0, 5)
        self.event_table.setHorizontalHeaderLabels(["#", "Peak ms", "Amplitude", "Baseline ms", "RT interval ms"])
        self.event_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.event_table.itemSelectionChanged.connect(self.center_on_selected_event)
        event_layout.addWidget(self.event_table)
        event_panel_layout.addWidget(event_group, stretch=1)
        results_splitter.setSizes([840, 180])
        self._apply_state_to_form()
        self._set_compact_settings_widths()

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
        exclusion_settings.enabled = self.exclusion_group.isChecked()
        exclusion_settings.start_pulse_ms = self.start_pulse.text().strip()
        exclusion_settings.end_pulse_ms = self.end_pulse.text().strip()
        exclusion_settings.start_glitch_ms = self.start_glitch.text().strip()
        exclusion_settings.end_glitch_ms = self.end_glitch.text().strip()
        filter_settings = self.state.filter_settings
        filter_settings.enabled = self.filtering_group.isChecked()
        filter_settings.stopband_frequencies_hz = self.filter_frequencies.text().strip()
        filter_settings.bandwidth_hz = self.filter_bandwidth.value()
        filter_settings.backend = str(self.filter_backend.currentData() or "native")
        filter_settings.matlab_repo_path = self.matlab_repo_path.text().strip()
        filter_settings.matlab_executable = self.matlab_executable.text().strip() or "matlab"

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
        self.status.setText("Filtering and detecting events...")
        QtWidgets.QApplication.processEvents()
        try:
            recording, working_trace = self._prepare_detection_trace()
            self.state.recording = recording
            self.state.filtered_trace = working_trace
            self.state.events = detect_events(
                recording,
                self.state.settings,
                self.state.exclusion_settings,
                trace_override=working_trace,
            )
            self.analysis_result = analyze_events(
                recording,
                self.state.events,
                self.state.settings,
                self.state.exclusion_settings,
                trace_override=self._display_trace(),
            )
        except Exception as exc:
            self.status.setText("Detection failed.")
            QtWidgets.QMessageBox.critical(self, "Detection Failed", str(exc))
            return
        self._baseline_edit_index = None
        self._refresh_plot()
        self._refresh_table()
        self._refresh_analysis()
        self.status.setText(f"Detected {len(self.state.events)} events using {self.filter_backend.currentText()}.")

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

    def _toggle_settings_panel(self, checked: bool) -> None:
        self.settings_panel.setVisible(checked)
        self.settings_toggle.setArrowType(QtCore.Qt.DownArrow if checked else QtCore.Qt.RightArrow)

    def _set_compact_settings_widths(self) -> None:
        narrow_widgets = [
            self.amp_lo,
            self.amp_hi,
            self.max_ttp,
            self.baseline_duration,
            self.integration_period,
            self.smooth_window,
            self.rt_interval,
            self.rt_bin_size,
            self.filter_frequencies,
            self.filter_bandwidth,
            self.matlab_executable,
            self.start_pulse,
            self.end_pulse,
            self.start_glitch,
            self.end_glitch,
        ]
        for widget in narrow_widgets:
            widget.setFixedWidth(150)

        self.filter_backend.setFixedWidth(260)
        self.matlab_repo_path.setFixedWidth(360)

    def _prepare_detection_trace(self) -> tuple[Recording, np.ndarray]:
        assert self.state.recording is not None
        recording = self.state.recording
        source_trace = self._source_trace()
        filter_settings = self.state.filter_settings
        if not filter_settings.enabled:
            return recording, source_trace

        if filter_settings.backend == "matlab_load_filter":
            if self.state.settings.voltage_clamp:
                raise RuntimeError("The MATLAB loadABF + filterMinis backend currently supports the default trace channel only.")
            raw_trace, filtered, matlab_dt, matlab_sweeps = matlab_load_and_filter_abf(
                recording.path,
                filter_settings,
                minis_repo=filter_settings.matlab_repo_path,
                matlab_executable=filter_settings.matlab_executable,
            )
            matlab_recording = Recording(
                path=recording.path,
                sample_interval_ms=matlab_dt,
                trace=raw_trace,
                current=recording.current if recording.current.size == raw_trace.size else raw_trace,
                sweep_count=matlab_sweeps,
                sweep_sample_count=int(raw_trace.size / matlab_sweeps) if matlab_sweeps else None,
            )
            return matlab_recording, filtered

        if filter_settings.backend == "matlab_filter":
            return recording, matlab_filter_trace(
                recording,
                source_trace,
                filter_settings,
                self.state.exclusion_settings,
                minis_repo=filter_settings.matlab_repo_path,
                matlab_executable=filter_settings.matlab_executable,
            )

        return recording, filter_trace(
            recording,
            source_trace,
            filter_settings,
            self.state.exclusion_settings,
        )

    def _filtered_trace(self, source_trace: np.ndarray | None = None) -> np.ndarray:
        assert self.state.recording is not None
        if source_trace is None:
            source_trace = self._source_trace()
        if self.state.filter_settings.enabled and self.state.filter_settings.backend == "native":
            return filter_trace(
                self.state.recording,
                source_trace,
                self.state.filter_settings,
                self.state.exclusion_settings,
            )
        return source_trace

    def _display_trace(self) -> np.ndarray:
        assert self.state.recording is not None
        filtered = self.state.filtered_trace if self.state.filtered_trace is not None else self._filtered_trace()
        return detect_smoothed_trace(self.state.recording, self.state.settings, trace_override=filtered)

    def _baseline_pick_tolerance(self) -> int:
        if self.state.recording is None:
            return 10
        return max(5, int(round(2.0 / self.state.recording.sample_interval_ms)))

    def _apply_state_to_form(self) -> None:
        widgets = [
            self.amp_lo,
            self.amp_hi,
            self.max_ttp,
            self.baseline_duration,
            self.integration_period,
            self.smooth_window,
            self.rt_interval,
            self.rt_bin_size,
            self.down_going,
            self.voltage_clamp,
            self.exclusion_group,
            self.start_pulse,
            self.end_pulse,
            self.start_glitch,
            self.end_glitch,
            self.filtering_group,
            self.filter_frequencies,
            self.filter_bandwidth,
            self.filter_backend,
            self.matlab_repo_path,
            self.matlab_executable,
        ]
        for widget in widgets:
            widget.blockSignals(True)
        try:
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
            self.exclusion_group.setChecked(self.state.exclusion_settings.enabled)
            self.start_pulse.setText(self.state.exclusion_settings.start_pulse_ms)
            self.end_pulse.setText(self.state.exclusion_settings.end_pulse_ms)
            self.start_glitch.setText(self.state.exclusion_settings.start_glitch_ms)
            self.end_glitch.setText(self.state.exclusion_settings.end_glitch_ms)
            self.filtering_group.setChecked(self.state.filter_settings.enabled)
            self.filter_frequencies.setText(self.state.filter_settings.stopband_frequencies_hz)
            self.filter_bandwidth.setValue(self.state.filter_settings.bandwidth_hz)
            backend_index = self.filter_backend.findData(self.state.filter_settings.backend)
            self.filter_backend.setCurrentIndex(max(0, backend_index))
            self.matlab_repo_path.setText(self.state.filter_settings.matlab_repo_path)
            self.matlab_executable.setText(self.state.filter_settings.matlab_executable)
        finally:
            for widget in widgets:
                widget.blockSignals(False)


def run(argv: list[str]) -> int:
    app = QtWidgets.QApplication(argv)
    pg.setConfigOptions(antialias=True)
    window = MinisMainWindow()
    window.show()
    return app.exec()
