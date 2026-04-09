# MATLAB to Python Conversion Checklist

This checklist is for tracking functional parity between the MATLAB `minis` package and the native Python port.

It is organized by:
- user-facing workflows
- MATLAB entry points
- helper functions and subsystems
- outputs and artifacts
- parity criteria

This is intended as a migration control document, not a promise that every helper needs a one-to-one rewrite. Some MATLAB GUI-only helpers can disappear if the Python architecture replaces them cleanly.

## 1. Primary MATLAB entry points

- `minis.m`
  Main GUI application.
  Status: not ported.
  Python target: `app.py` plus supporting dialogs/widgets.

- `minisHeadless.m`
  Programmatic API that validates input, dispatches tasks, and returns status/output.
  Status: not ported.
  Python target: future headless service layer / CLI / API module.

- `detectMinisStandalone.m`
  Main detection orchestration path for standalone use.
  Status: partially ported conceptually.
  Python target: `detector.py` plus service orchestration.

- `preprocessMinis.m`
  Preprocessing workflow.
  Status: not ported.

- `errorMinis.m`
  Error-bound estimation workflow.
  Status: not ported.

- `manualFittingMinis.m`
  Manual fitting workflow.
  Status: not ported.

- `optimiseMinis.m`
  Automated optimization / fitting workflow.
  Status: not ported.

- `simulateDetectEvaluate.m`
  Simulation, detection, and evaluation workflow.
  Status: not ported.

- `dataMinis.m`
  Multi-file / directory data workflow.
  Status: not ported.

## 2. User-facing workflow parity

### A. Launch and app shell

- Open main GUI
- Initialize default parameters
- Restore/load previous settings if applicable
- Display MATLAB-style parameter groups
- Open figures/windows correctly

Python parity target:
- native desktop app starts reliably
- settings are visible, editable, and persistable
- no MATLAB dependency for normal use

### B. File loading

- Load ABF file
- Read sweep voltage/current
- preserve metadata:
  - filename
  - sampling interval `dt`
  - number of sweeps / episodes
  - current vs voltage channels

MATLAB functions:
- `loadABF.m`
- `abf2load.m`
- `abfload.m`

Python status:
- basic ABF loading implemented in `abf_io.py`

Parity checks:
- same sample interval
- same sweep count
- same trace polarity and units handling
- same current/voltage selection behavior

### C. Excluded times

- Parse target/noise pulse windows
- Parse target/noise glitch windows
- Validate vectors and lengths
- Convert excluded times into excluded indices or cropped data

MATLAB functions:
- `initPulseTarget.m`
- `initPulseNoise.m`
- `initGlitchTarget.m`
- `initGlitchNoise.m`
- `initExclTimesTarget.m`
- `initExclTimesNoise.m`
- `calcExcludedTimes.m`
- `cropData.m`
- `testExcludedTimes.m`

Status:
- not ported

Parity checks:
- same interpretation of `...` and optional empty values
- same sweep-relative exclusion behavior
- same crop vs mark-excluded behavior

### D. Filtering and spectrum analysis

- FFT / frequency spectrum
- identify noise frequencies
- user-provided stop bands
- notch / stop-band filtering
- respect excluded pulse regions during filtering

MATLAB functions:
- `filterMinis.m`
- `fftMinis` subfunction inside `filterMinis.m`

Status:
- not ported

Parity checks:
- comparable spectrum output
- comparable filtered trace
- same stop-band semantics

### E. Event detection

Core behavior:
- smooth trace
- identify peaks
- measure baseline
- apply amplitude bounds
- compute rise time
- reject false candidates
- maintain refractory / integration period
- support down-going events
- support voltage clamp mode
- optionally run in parallel

MATLAB functions:
- `detectMinis.m`
- `detectionAlgorithmSerial` in `detectMinis.m`
- `detectionAlgorithmParallel` in `detectMinis.m`
- `correctBL` in `detectMinis.m`
- `calcRT.m`
- `calcDecay` in `detectMinis.m`
- `detectMinisStandalone.m`
- `thrMinis.m`

Python status:
- first-pass native detector implemented
- not MATLAB-equivalent yet

Parity checks:
- event count on reference ABFs
- peak times
- amplitudes
- baselines
- rise times
- refractory behavior
- polarity handling

### F. Manual event editing

- show summary plot
- add event by click
- delete event by click
- edit baseline by click sequence
- navigate intervals
- zoom in/out
- freeze y axis
- show help

MATLAB functions:
- `manualAdjust` in `detectMinis.m`
- `bringHelp` in `detectMinis.m`
- plot handling in `detectMinis.m`

Python status:
- basic add/delete/baseline adjustment implemented
- navigation/help parity not yet complete

Parity checks:
- same conceptual editing model
- edits recompute amplitude and rise-time fields correctly
- event list updates correctly after add/delete/edit

### G. Waveform and rise-time analyses

- average waveform estimation
- rise-time distribution of large events
- tau estimates / waveform parameters

MATLAB functions:
- `averageWaveEffect.m`
- `averageWaveform.m`
- `averageWaveformTau.m`
- `initWaveform.m`

Status:
- not ported

Parity checks:
- average trace shape
- average/median amplitude outputs
- rise-time histogram outputs
- tau estimates

### H. Event classification and statistics

- amplitude histograms
- rise-time histograms
- 2D classification
- SD estimates
- cliff detection / distribution stats

MATLAB functions:
- `classifyMinis.m`
- `classifyMinisNeg.m`
- `stdMinis.m`
- `detectCliff.m`
- `bimodalitycoeff.m`
- `hist2d.m`
- `dprime_simple.m`

Status:
- not ported

Parity checks:
- histogram binning
- SD columns
- distribution summary values

### I. Comparison workflows

- target vs noise comparisons
- compare sweeps
- unequal sweep comparisons
- amplitude/rise-time comparison outputs

MATLAB functions:
- `compareMinis.m`
- `compareSweeps.m`
- `compareSweepsAmps.m`
- `compareSweepsAmpsOptim.m`
- `compareSweepsOptim.m`
- `compareSweepsPartial.m`
- `compareUneqSweeps.m`
- `deconvMinis.m`
- `estimateNoiseMinis.m`

Status:
- not ported

### J. Simulation workflows

- simulate minis
- position simulated events
- resimulate traces
- run simulation + detect + evaluate pipeline

MATLAB functions:
- `simulateMinis.m`
- `resimulateMinis.m`
- `simulateDetectEvaluate.m`
- `finiteCableLumped.m`
- `sampleMinis` / `positionMinis` in `simulateMinis.m`

Status:
- not ported

### K. Optimization workflows

- optimization parameter bounds
- genetic algorithm optimization
- resume optimization
- save/load optimization state

MATLAB functions:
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

Status:
- not ported

### L. Error bound workflows

- estimate amplitude / rise-time / 2D error bounds
- save error-bound data
- load optimization data back in

MATLAB functions:
- `estErrBounds.m`
- `estErrBounds2.m`
- `errorAmps.m`
- `multiErrorBounds.m`
- `saveErrorBounds.m`

Status:
- not ported

### M. Save/export workflows

- event log export
- reduced event log export
- target event log export
- graph export
- settings conversion and persistence

MATLAB functions:
- `saveEventLog.m`
- `saveTargetEventLog.m`
- `saveTargetEventLogReduced.m`
- `settings2input.m`
- `figureMinis.m`
- `findFile.m`

Status:
- not ported

Parity checks:
- same exported columns
- same field ordering
- same file naming and graph generation behavior where needed

## 3. GUI-specific MATLAB files

These are mostly GUI implementation details, not core science logic. They may map to different Python widgets rather than one-to-one ports.

- `minis.fig`
- `minisOptions.fig`
- `changeParametersGUI.fig`
- `errorMinis.fig`
- `manualFitMinisGUI.fig`
- `preprocessMinis.fig`

MATLAB GUI controllers:
- `minisOptions.m`
- `changeParametersGUI.m`
- `manualFitMinisGUI.m`
- `noiseFilterDlg.m`
- `minisPan.m`
- `minisZoom.m`

Status:
- replace with native Qt widgets

## 4. Inputs that must map correctly

### Detection settings

- `SWstart`
- `BLduration`
- `refractoryPeriod`
- `Amplobound`
- `Ampupbound`
- `smoothWindow`
- `smoothWindowLite`
- `RTinterval`
- `downGoing`
- `voltageClamp`

### Filtering settings

- `state`
- `pulseEnd`
- `filtfs`

### Waveform settings

- `estimate`
- `riseTimeArrayExt`
- `tau_m`

### Classification settings

- `amplitudeArray`
- `amplitudeArrayExt`
- `riseTimeArray`
- `riseTimeArrayExt`

### Optimization settings

- `bounds`
- `nGenerations`
- `parallelCores`
- `fullParallel`
- `tauRange`
- `cluster`
- `clusterProfile`
- `cliff`
- `figureDisplay`
- `SDlobound`
- `SDupbound`
- `estimateTauLo`
- `estimateTauHi`
- `optimisationData`
- `resumeOptimisation`

### Excluded-time settings

- `startPulseTarget`
- `endPulseTarget`
- `startGlitchTarget`
- `endGlitchTarget`
- `startPulseNoise`
- `endPulseNoise`
- `startGlitchNoise`
- `endGlitchNoise`

## 5. Outputs that must map correctly

### Detection event matrix

The MATLAB detector stores event rows with columns for:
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
- rise time
- 10-90% or 20-80% rise-time values and marks
- rise-time indices
- values at rise-time marks
- decay

Python parity target:
- explicit event dataclass / dataframe with named fields
- no hidden column-number semantics in application code

### Additional outputs used across workflows

- filtered trace
- waveform structure
- rise-time distributions
- histogram data
- SD values
- figure handles in MATLAB
- optimization fitness and parameter outputs
- simulation event matrices
- spectra

## 6. Control-flow parity for main tasks

### Detection flow

1. Load ABF or preloaded data.
2. Build detection parameters.
3. Build excluded-time representation.
4. Optionally crop excluded regions.
5. Optionally filter trace.
6. Smooth trace.
7. Find candidate peaks.
8. Estimate baseline for each candidate.
9. Check amplitude bounds.
10. Compute rise-time metrics.
11. Reject/keep candidate.
12. Assemble event matrix.
13. Display summary plots.
14. Optionally enter manual edit mode.
15. Optionally estimate waveform.
16. Optionally save/export.

### Headless flow

1. Validate input structure.
2. Dispatch by task name:
   - preprocess
   - detection
   - detectionHeadless
   - detectCompare
   - errorBounds
   - autoDistributionFit
   - simulation
   - simulationHeadless
3. Return status + task-specific output structure.

### Optimization flow

1. Load target/noise data.
2. Detect events / estimate noise.
3. Build objective data.
4. Configure GA bounds/options.
5. Run optimization.
6. Evaluate fitness/error terms.
7. Save/reload optimization state.

## 7. Recommended migration order

1. ABF loading and metadata parity
2. Detection settings model parity
3. Excluded-time parsing and validation
4. Filtering parity
5. Core detector parity
6. Manual editor parity
7. Event export parity
8. Waveform/rise-time analysis parity
9. Comparison workflows
10. Simulation workflows
11. Optimization workflows
12. Error-bound workflows

## 8. Validation checklist for each migrated function

For each MATLAB function or subsystem:

- Input schema mapped?
- Units preserved?
- Default values preserved?
- Optional arguments preserved?
- Edge cases preserved?
- Numerical output compared on reference ABF?
- GUI behavior mapped or intentionally replaced?
- Export format matched?
- Regression test added?

## 9. Reference ABF/data test set

Recommended parity fixtures:

- bundled sample:
  - `p131c_0011_sw6-10.abf`
- one upward-event example
- one downward-event example
- one voltage-clamp example
- one noisy recording with exclusions
- one optimization/reference dataset

## 10. Current Python-port status summary

Already started in `python_port`:
- native package scaffold
- ABF loading
- app state and settings models
- simple event detector
- basic manual event editing
- migration plan documents

Still missing for scientific parity:
- most of the MATLAB detector details
- filtering logic
- waveform/rise-time analysis
- exports
- simulations
- optimization
- error-bound workflows

