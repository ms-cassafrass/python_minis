# MATLAB to Python Conversion Checklist

This checklist tracks functional parity between the MATLAB `minis` package and
the native Python package in this repository.

Last audited against the current Python code: 2026-04-10.

## Status Legend

- Implemented: present in Python and wired into the app or package.
- Partial: present, but incomplete or not MATLAB-equivalent.
- Not ported: no meaningful Python implementation yet.
- Divergent: implemented in Python, but behavior differs from MATLAB in a way
  that can affect scientific output.

## Current Python Scope

Python currently provides:

- Implemented: native package scaffold under `src/minis_python`.
- Implemented: PySide6 desktop app shell.
- Partial: ABF file loading through `pyabf`, including sweep concatenation.
- Partial: voltage/current trace selection using channel-name prefixes.
- Partial: single-file GUI detection.
- Partial: simple multi-file batch detection.
- Partial: interactive add/delete/baseline event editing.
- Partial: stop-band filtering controls and filtering.
- Implemented: CSV event export.
- Implemented: batch summary CSV export.
- Implemented: JSON settings save/load.
- Partial: MATLAB-style tab-delimited event-log export.
- Partial: average waveform and rise-time summary views.
- Implemented: event dataclass with named fields for MATLAB-style event values.

Python is not currently MATLAB-equivalent for detection, filtering, waveform
analysis, excluded-time handling, batch/data workflows, optimization,
simulation, or error-bound workflows.

## Primary MATLAB Entry Points

| MATLAB entry point | Python target | Status | Notes |
| --- | --- | --- | --- |
| `minis.m` | `app.py` plus future dialogs/widgets | Partial | Basic GUI exists. Full MATLAB workflow screens are not ported. |
| `minisHeadless.m` | future CLI/API/service layer | Not ported | No headless parity API exists. |
| `detectMinisStandalone.m` | future orchestration layer plus `detector.py` | Partial | Python has direct detector utilities and batch wrapper, not the MATLAB orchestration flow. |
| `detectMinis.m` | `detector.py` | Partial / Divergent | Python detector is a first-pass peak detector, not the MATLAB algorithm. |
| `filterMinis.m` | `filtering.py` | Partial / Divergent | Python applies simpler Butterworth bandstop filtering. No MATLAB FFT/spectrum workflow parity. |
| `loadABF.m` | `abf_io.py` | Partial / Divergent | Python loads via `pyabf`, but sweep concatenation and channel selection are not MATLAB-equivalent. |
| `preprocessMinis.m` | future module | Not ported | No preprocessing workflow. |
| `dataMinis.m` | future batch/data workflow | Not ported | Python has simple selected-file batch detection only. |
| `compareMinis.m` and sweep comparison helpers | future comparison module | Not ported | No target-vs-noise comparison workflow. |
| `simulateMinis.m` / `simulateDetectEvaluate.m` | future simulation module | Not ported | No simulation workflow. |
| `optimiseMinis.m` and fitness helpers | future optimization module | Not ported | No optimization workflow. |
| `errorMinis.m` and error-bound helpers | future error-bound module | Not ported | No error-bound workflow. |
| `manualFittingMinis.m` | future fitting/editor module | Not ported | Basic event editing exists, but not manual fitting. |

## User-Facing Workflow Parity

### A. Launch and App Shell

Status: Partial.

Implemented:

- Native desktop app starts through the `minis-python` console script.
- Main window includes load, detect, analyze, batch, export, settings, and clear controls.
- Detection/filter settings are editable in the main window.

Missing or divergent:

- MATLAB-style grouped options dialogs are not ported.
- MATLAB settings `.mat` compatibility is not implemented.
- No full MATLAB task launcher for preprocessing, comparison, simulation, optimization, or error bounds.

Parity checks still needed:

- App starts on supported platforms after fresh install.
- Settings round-trip from UI to saved file and back.
- Default values match MATLAB where intended.

### B. File Loading

Status: Partial / Divergent.

Implemented:

- Loads ABF files with `pyabf`.
- Stores path, sample interval, trace, current array, and sweep count.

Known divergence:

- Python now concatenates sweeps, but this still needs validation against MATLAB output on reference multi-sweep ABFs.
- Python selects voltage/current channels using `V*` and `I*` channel-name prefixes with fallbacks; this still needs validation against MATLAB channel-selection behavior.
- Python now reads current from an ADC data channel rather than `sweepC`, but voltage-clamp parity still depends on channel names in the ABF.

Parity checks still needed:

- Same sample interval as MATLAB.
- Same total sample count for multi-sweep ABFs.
- Same voltage/current channel selection.
- Same units and polarity.

### C. Excluded Times

Status: Not ported.

Missing:

- Target/noise pulse windows.
- Target/noise glitch windows.
- `...` parsing and validation.
- Excluded-index expansion around event search windows.
- Crop-vs-mark-excluded behavior.
- Filtering that avoids excluded pulse regions.

MATLAB references:

- `initPulseTarget.m`
- `initPulseNoise.m`
- `initGlitchTarget.m`
- `initGlitchNoise.m`
- `initExclTimesTarget.m`
- `initExclTimesNoise.m`
- `calcExcludedTimes.m`
- `cropData.m`
- `testExcludedTimes.m`

### D. Filtering and Spectrum Analysis

Status: Partial / Divergent.

Implemented:

- User can enable stop-band filtering.
- User can enter comma-separated stop-band frequencies.
- Python applies Butterworth bandstop filters with `scipy.signal.butter` and `filtfilt`.

Known divergence:

- MATLAB supports filtering states `on`, `off`, and `spectrum`; Python has enabled/disabled only.
- MATLAB computes FFT spectrum output and identifies candidate noise frequencies; Python does not.
- Python now uses `buttord` with MATLAB-like passband/stopband parameters and caps order by the configured filter order. Spectrum workflow and excluded-region filtering are still missing.
- MATLAB filters sweep-by-sweep and respects excluded pulse regions; Python filters the full trace.

Parity checks still needed:

- Comparable filtered trace on reference ABFs.
- Spectrum output parity if spectrum workflow is ported.
- Same stop-band frequency semantics.

### E. Event Detection

Status: Partial / Divergent.

Implemented:

- Selects voltage or current source.
- Supports down-going event detection by inverting the working signal.
- Smooths the working trace.
- Uses `find_peaks` to collect candidate peaks.
- Applies MATLAB-like strongest-future-peak and previous-accepted refractory checks.
- Picks a baseline using a trough-oriented search window with previous-peak constraints.
- Applies amplitude lower/upper bounds.
- Applies rise-shape correction passes, including baseline correction and limited backward peak shifting.
- Computes peak, baseline, amplitude, rise markers, selected RT interval, and decay.

Known divergence:

- Python now uses a Gaussian-style smoother modeled after MATLAB `gsmooth`; numerical parity still needs validation.
- MATLAB removes candidate peaks in expanded excluded windows; Python has no excluded-time support.
- Python refractory, baseline, and rise-shape logic is now modeled more closely on MATLAB `detectionAlgorithmSerial`, but has not been numerically validated against MATLAB event logs.
- Excluded-time handling is still missing, so detector parity will remain incomplete for recordings with pulse/glitch windows.
- Python includes a limited secondary-overlap candidate path, but this still needs validation against MATLAB's alternate trough logic.
- Python automatic detection now stores values from the smoothed working trace; manual edited events may still differ because the GUI displays the filtered unsmoothed trace.
- MATLAB indices are 1-based; Python event indices are 0-based.
- Python default `amplitude_lower_bound` now matches MATLAB's `0.02`.

Parity checks still needed:

- Event count on reference ABFs.
- Peak time/index parity.
- Baseline start/end parity.
- Amplitude parity.
- Rise-time marker parity.
- Decay parity.
- Down-going and voltage-clamp examples.
- Golden event-log regression tests.

### F. Manual Event Editing

Status: Partial / Divergent.

Implemented:

- Left-click can add an event.
- Right-click deletes nearest event.
- Left-click near a baseline marker arms baseline editing.
- Event table and plot update after edits.

Known divergence:

- MATLAB supports keyboard navigation, zoom, y-axis lock, and help during manual editing.
- MATLAB manual add searches between neighboring events and recalculates baseline/RT/decay using the displayed processed signal.
- Python manual add and baseline update now accept the GUI working trace, so filtered-trace edits no longer fall back to raw data. Smoothing/display parity still needs validation.

Parity checks still needed:

- Add/delete/edit parity on known traces.
- Correct recomputation of amplitude, RT interval, and decay after editing.
- Filtered-trace editing consistency.

### G. Waveform and Rise-Time Analysis

Status: Partial / Divergent.

Implemented:

- Computes fixed snippets around event peaks.
- Displays average waveform.
- Displays rise-time histogram.
- Reports event count, mean/median amplitude, and mean/median rise-time value.

Known divergence:

- MATLAB average waveform workflows select large events, handle excluded times, estimate waveform parameters, and estimate tau.
- Python does not estimate tau.
- Python analysis now summarizes `event.rt_interval_ms`, but MATLAB rise-time parity still needs validation.
- Python average waveform snippet window is simpler than MATLAB's average-waveform logic.

MATLAB references:

- `averageWaveEffect.m`
- `averageWaveform.m`
- `averageWaveformTau.m`
- `initWaveform.m`

Parity checks still needed:

- Average trace shape.
- Top-amplitude event selection.
- Rise-time distribution bins.
- Tau and waveform parameter outputs.

### H. Event Classification and Statistics

Status: Not ported, except for basic summary stats.

Implemented:

- Basic event count.
- Mean/median amplitude.
- Mean/median rise-time summary.

Missing:

- Amplitude classification bins.
- Rise-time classification bins matching MATLAB settings.
- 2D histograms.
- Total SD.
- 15 ms adjusted SD.
- 30 ms adjusted SD.
- Pseudo-noise SD.
- Cliff/dprime/bimodality statistics.

MATLAB references:

- `classifyMinis.m`
- `classifyMinisNeg.m`
- `stdMinis.m`
- `detectCliff.m`
- `bimodalitycoeff.m`
- `hist2d.m`
- `dprime_simple.m`

### I. Comparison Workflows

Status: Not ported.

Missing:

- Target vs noise comparison.
- Sweep comparison.
- Unequal sweep comparison.
- Partial sweep comparison.
- Amplitude/rise-time comparison outputs.
- Deconvolution/noise-estimation workflow.

MATLAB references:

- `compareMinis.m`
- `compareSweeps.m`
- `compareSweepsAmps.m`
- `compareSweepsAmpsOptim.m`
- `compareSweepsOptim.m`
- `compareSweepsPartial.m`
- `compareUneqSweeps.m`
- `deconvMinis.m`
- `estimateNoiseMinis.m`

### J. Simulation Workflows

Status: Not ported.

Missing:

- Simulated minis.
- Event positioning.
- Resimulation.
- Simulation plus detection plus evaluation.
- Cable model helpers.

MATLAB references:

- `simulateMinis.m`
- `resimulateMinis.m`
- `simulateDetectEvaluate.m`
- `finiteCableLumped.m`

### K. Optimization Workflows

Status: Not ported.

Missing:

- Optimization parameter bounds.
- Genetic algorithm optimization.
- Fitness calculation.
- Resume optimization.
- Cluster/parallel optimization controls.
- Save/load optimization state.

MATLAB references:

- `optimiseMinis.m`
- `fitnessMinis.m`
- `fitnessEval.m`
- `fitnessCore.m`
- `fitnessMulti.m`
- `fitnessSingle.m`
- `fitPreEval.m`
- `fitPostEval.m`
- `negativeFitness.m`
- `runsFitness.m`
- `customOutput.m`
- `customPlotGA.m`
- `initOptimParam.m`

### L. Error-Bound Workflows

Status: Not ported.

Missing:

- Amplitude error bounds.
- Rise-time error bounds.
- 2D error bounds.
- Error-bound save/load outputs.

MATLAB references:

- `estErrBounds.m`
- `estErrBounds2.m`
- `errorAmps.m`
- `multiErrorBounds.m`
- `saveErrorBounds.m`

### M. Save and Export Workflows

Status: Partial.

Implemented:

- Event CSV export.
- Batch summary CSV export.
- JSON settings save/load.
- MATLAB-style tab-delimited event-log export for current event list.

Known divergence or missing:

- MATLAB `.mat` settings files are not supported.
- Reduced target event log workflow is not ported.
- Target/noise event log workflow is not ported.
- Graph/figure export workflows are not ported.
- Event-log index base differs unless explicitly converted.
- Exported values may differ from MATLAB because detection/filtering/RT logic differs.

MATLAB references:

- `saveEventLog.m`
- `saveTargetEventLog.m`
- `saveTargetEventLogReduced.m`
- `settings2input.m`
- `figureMinis.m`
- `findFile.m`

## Input Mapping Requirements

### Detection Settings

| MATLAB setting | Python field | Status |
| --- | --- | --- |
| `SWstart` | `max_time_to_peak_ms` | Implemented |
| `BLduration` | `baseline_duration_ms` | Implemented |
| `refractoryPeriod` | `peak_integration_period_ms` | Partial |
| `Amplobound` | `amplitude_lower_bound` | Implemented |
| `Ampupbound` | `amplitude_upper_bound` | Implemented |
| `smoothWindow` | `smooth_window_ms` | Partial / Divergent smoothing algorithm |
| `smoothWindowLite` | no equivalent | Not ported |
| `RTinterval` | `rt_interval_label` | Partial |
| `downGoing` | `down_going` | Partial / Divergent stored-value semantics |
| `voltageClamp` | `voltage_clamp` | Partial / needs channel-selection parity |

### Filtering Settings

| MATLAB setting | Python field | Status |
| --- | --- | --- |
| `state` | `enabled` | Partial |
| `pulseEnd` | no equivalent | Not ported |
| `filtfs` | `stopband_frequencies_hz` | Partial |
| filter order from `buttord` | `filter_order` | Partial |
| excluded pulse windows | no equivalent | Not ported |

### Other Settings

| MATLAB setting group | Python status |
| --- | --- |
| waveform settings | Not ported, except simple analysis view |
| classification settings | Not ported |
| optimization settings | Not ported |
| excluded-time settings | Not ported |
| target/noise workflow settings | Not ported |

## Output Mapping Requirements

### Detection Event Matrix

The MATLAB detector stores rows with columns for:

- peak value
- peak time
- peak index
- amplitude
- baseline value
- baseline start time
- baseline end time
- baseline start index
- baseline end index
- element-wise rise-time length
- 0-100% rise time
- 10-90% or 20-80% RT interval
- RT time marks
- RT indices
- values at RT marks
- decay time
- optional SD/waveform/tau columns

Python currently stores named event fields for the core 22-column event-log
shape, but optional SD/waveform/tau columns are not implemented.

Known output divergences:

- Python indices are 0-based.
- MATLAB event logs are 1-based by convention.
- Python values may mix raw and working-trace values.
- Python rise-time summaries use `rt_interval_ms`; numerical parity still needs validation.
- Optional MATLAB columns are not produced.

## Recommended Migration Order

1. ABF loading and metadata parity.
2. Detection setting defaults and schema parity.
3. Excluded-time parsing, validation, and crop/exclude behavior.
4. MATLAB-compatible filtering and spectrum workflow.
5. MATLAB-compatible smoothing.
6. MATLAB-compatible core detector baseline/refractory/rise-shape logic.
7. MATLAB-compatible RT calculation.
8. Manual editor parity and filtered-trace consistency.
9. Event export parity, including 1-based MATLAB-compatible indices if required.
10. Waveform/rise-time/tau analysis parity.
11. Classification and SD statistics.
12. Comparison workflows.
13. Simulation workflows.
14. Optimization workflows.
15. Error-bound workflows.

## Validation Checklist

For each migrated subsystem:

- Input schema mapped.
- Units preserved.
- Defaults preserved or deliberately documented as changed.
- MATLAB optional arguments represented or intentionally dropped.
- Edge cases covered.
- Output compared against MATLAB on reference data.
- GUI behavior mapped or intentionally replaced.
- Export format matched where parity is required.
- Regression tests added.

## Reference Data Needed

Recommended fixtures:

- bundled MATLAB sample `p131c_0011_sw6-10.abf`
- upward-event recording
- down-going-event recording
- voltage-clamp/current-channel recording
- multi-sweep ABF
- noisy recording with pulse/glitch exclusions
- target/noise comparison pair
- optimization/reference dataset

## Immediate Known Issues To Track

- Validate ABF sweep concatenation against MATLAB on reference multi-sweep files.
- Validate voltage-clamp current-channel selection against MATLAB.
- Validate manual edited events against MATLAB after filtered/smoothed display decisions are finalized.
- Validate detector event counts and event fields against MATLAB event logs after second-pass refractory/baseline/rise-shape changes.
- Validate Python RT-marker calculation against MATLAB `calcRT`.
- Filtering still lacks MATLAB FFT/spectrum and excluded-region workflow.
- `__pycache__` bytecode files are tracked in git and should be removed from version control.
- README install/run paths are stale for this checkout.
