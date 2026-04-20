# MATLAB Parity Progress

Date: 2026-04-20

## Scope

This branch tracks the ongoing effort to make the Python port replicate the MATLAB `minis` detector as closely as possible.

The work so far has focused on:

- excluded-time handling parity
- manual editing parity improvements
- waveform/average analysis parity improvements
- detector control-flow parity against `detectMinis.m`
- direct regression against the MATLAB Runtime-backed `minisPy` reference
- focused isolation of the remaining filter vs. detector mismatches

## Major Changes Implemented

### 1. Excluded Times

Added explicit exclusion settings and propagation through the Python pipeline.

Files:

- `src/minis_python/models.py`
- `src/minis_python/export_io.py`
- `src/minis_python/exclusions.py`
- `src/minis_python/filtering.py`
- `src/minis_python/batch.py`
- `src/minis_python/app.py`

Status:

- detection exclusions now exist in the Python settings model
- exclusions are applied in batch runs, saved settings, and downstream analysis
- filtering behavior was updated to more closely mirror MATLAB `filterMinis.m`

### 2. Manual Editing

The editor path was moved closer to MATLAB behavior.

Files:

- `src/minis_python/app.py`
- `src/minis_python/detector.py`

Status:

- edits use the smoothed working trace
- local peak/baseline handling is closer to MATLAB neighbor-bounded logic

### 3. Waveform / Analysis

Waveform averaging and summary analysis were reworked.

Files:

- `src/minis_python/analysis.py`

Status:

- top-decile waveform averaging
- exclusion-aware waveform selection
- explicit rise-time bin sizing
- average tau-like decay estimate

### 4. Detector Control Flow

The detector was moved substantially closer to MATLAB `detectMinis.m`.

Files:

- `src/minis_python/detector.py`

Status:

- MATLAB-style one-based internal state
- closer serial acceptance/rejection flow
- exact-style helpers for rise-time and baseline correction
- direct decision-trace instrumentation for candidate-by-candidate audits

## Regression / Audit Harnesses Added

Files:

- `scripts/regression_vs_minispy.py`
- `scripts/matlab_early_trace_dump.m`
- `scripts/matlab_candidate_trace_dump.m`
- `scripts/matlab_filtfilt_reference_dump.m`
- `scripts/compare_filtfilt_variants.py`
- `scripts/matlab_filter_full_dump.m`

These scripts were added to:

- compare Python output against `minisPy`
- compare early filtered and smoothed traces
- compare detector decisions candidate-by-candidate
- isolate `filtfilt` behavior from the rest of the detector
- run the Python detector on MATLAB-filtered data only

## Key Findings So Far

### Detector Logic

One real logic mismatch was found and fixed:

- Python originally checked the "higher intervening peak" rule against the post-exclusion candidate list.
- MATLAB checks that rule against the full original `findpeaks` candidate list.

Fixing that removed the false early Python acceptance at `13.75 ms`.

### `findpeaks`

`findpeaks` is not the main remaining problem.

Result:

- Python local-max picking matches MATLAB on the same smoothed signal.
- The remaining peak mismatches come from differences in the filtered trace before smoothing, not from local-max selection logic.

### `gsmooth`

`gsmooth` is not the main remaining problem either.

Result:

- When Python smoothing is run on MATLAB-filtered data, the problematic tiny extrema are reproduced.
- That means the remaining mismatch is upstream of smoothing.

### Filtering

Filtering remains the dominant remaining source of mismatch.

Result:

- MATLAB and SciPy `buttord` / `butter` outputs are close but not numerically identical.
- SciPy `filtfilt` behavior also does not exactly match MATLAB.
- Isolated `filtfilt` experiments showed that some SciPy padding variants can be closer on short vectors, but the best isolated setting did not improve full end-to-end parity.
- The current code keeps the better overall SciPy path rather than the setting that only helped in the isolated test.

## Current End-to-End Status

### Python Full Pipeline vs MATLAB Reference

Recent parity state on `p131c_0011_sw6-10.abf`:

- Python events: `10062`
- MATLAB events: `10053`
- count delta: `+9`
- first Python peak: `33.25 ms`
- first MATLAB peak: `33.25 ms`

### Python Detector on MATLAB-Filtered Trace

Running only the downstream Python smoothing/detection pipeline on a MATLAB-filtered trace gave:

- Python events from MATLAB-filtered trace: `10049`
- MATLAB events: `10053`
- count delta: `-4`
- matched within `0.5 ms`: `10046`
- mean matched peak-time diff: `0.0 ms`
- mean matched amplitude diff: `0.000007`
- mean matched RT diff: `0.0293 ms`

Interpretation:

- the downstream Python detector is mostly aligned once filtering is taken out of the equation
- the dominant remaining mismatch is filtering
- a small downstream difference still remains

## Remaining Downstream Difference on MATLAB-Filtered Input

Using MATLAB-filtered input, the remaining downstream mismatch is localized:

- Python-only events: `3`
- MATLAB-only events: `7`

Python-only unmatched events:

- `40001.8 ms`
- `79998.55 ms`
- `99998.8 ms`

These are near sweep ends and likely indicate sweep-boundary handling differences.

MATLAB-only unmatched events:

- `16643.5 ms`
- `33332.6 ms`
- `50271.95 ms`
- `67263.35 ms`
- `83832.35 ms`
- `83843.95 ms`
- `83854.55 ms`

Interpretation:

- a few dense local clusters still differ in overlapping-event acceptance
- end-of-sweep behavior still differs slightly

## Best Next Steps

1. Use MATLAB-filtered input as the temporary parity baseline.
2. Instrument detector decision traces around the remaining unmatched event times.
3. Fix the final downstream differences first, because they are now small and localized.
4. Return to filter parity only after the downstream detector is fully aligned on MATLAB-filtered data.

## Notes

- Temporary local result files used during investigation were not intended for commit.
- The scripts added under `scripts/` are intended to stay in the repo as reusable parity/debug harnesses.
