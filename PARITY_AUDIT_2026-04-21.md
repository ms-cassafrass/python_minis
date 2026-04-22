# MATLAB Parity Audit

Date: 2026-04-21

Target Python repo: `C:\Users\Cassandra\Documents\CODE\minis-python-port`

Reference MATLAB repo: `C:\Users\Cassandra\Documents\CODE\minis`

## Executive Summary

The Python port has moved beyond the original scaffold. It now contains meaningful MATLAB-oriented detector control flow, exclusion settings, analysis improvements, and reusable parity scripts. The largest remaining blocker is still filtering: MATLAB `filterMinis.m` and SciPy `buttord` / `butter` / `filtfilt` are close enough to preserve the first event, but not close enough for full event-count parity.

Because filtering changes the smoothed peak landscape, the Python port should treat MATLAB `filterMinis.m` as the current parity baseline whenever MATLAB is available. This audit also found that strict parity requires loading the source trace with MATLAB `loadABF.m`, not only filtering a Python/`pyabf`-loaded trace. Native `pyabf` loading and SciPy filtering should remain as fallback and comparison paths until equivalent replacements are proven.

## Current Reference Test

ABF: `C:\Users\Cassandra\Documents\CODE\minis\p131c_0011_sw6-10.abf`

Settings:

- stop-band filtering: `50, 150 Hz`
- amplitude lower bound: `0.02`
- amplitude upper bound: `10`
- max time to peak: `10 ms`
- baseline duration: `2 ms`
- peak integration period: `2.5 ms`
- smoothing window: `1.5 ms`
- rise-time interval: `10-90%`

## Test Results From This Audit

Python detector on native SciPy-filtered trace:

- event count: `10062`
- first peak: `33.25 ms`
- last peak: `99998.8 ms`

Python detector on `pyabf` trace filtered by MATLAB `filterMinis.m`:

- event count: `10050`
- first peak: `33.25 ms`
- last peak: `99998.8 ms`
- mean amplitude: `0.05636512418677921`
- median amplitude: `0.03410696804059654`
- mean rise time: `1.9284676616915426 ms`
- median rise time: `1.45 ms`

Python detector on MATLAB `loadABF.m` trace filtered by MATLAB `filterMinis.m`:

- event count: `10049`
- MATLAB direct `detectMinis.m` event count: `10049`
- count delta: `0`
- matched within `0.5 ms`: `10049`
- mean absolute peak-time delta: `0.0 ms`
- max absolute peak-time delta: `0.0 ms`
- first sequence divergence: none

Previous MATLAB Runtime-backed reference result from 2026-04-20:

- MATLAB events: `10053`
- Python events from MATLAB-filtered trace: `10049`
- matched within `0.5 ms`: `10046`

Interpretation:

- Using MATLAB filtering on the `pyabf` trace collapses most of the mismatch, but a small source-trace discrepancy remains.
- The first remaining missed event occurred at `6147.9 ms`: Python measured a secondary-candidate amplitude of `0.019993326`, just below the strict `0.02` threshold, while MATLAB measured it at the threshold and accepted it.
- Using MATLAB `loadABF.m` plus MATLAB `filterMinis.m` removes the remaining event-count and event-timing discrepancy on this reference file.
- The current strict-parity baseline should therefore be MATLAB load plus MATLAB filtering, with Python detection downstream.

## Codebase Status

### Implemented / Mostly Aligned

- ABF loading through `pyabf`
- sweep concatenation into a single trace
- user-editable detection/filter settings
- exclusion settings model and mask expansion
- MATLAB-like Gaussian smoothing
- MATLAB-like local peak finder
- detector decision trace instrumentation
- MATLAB-style event dataclass fields
- CSV and MATLAB-style text export
- basic GUI, manual add/delete, baseline edit, and batch path

### Partial / Still Needs Parity Work

- ABF channel selection and sweep metadata parity
- MATLAB filtering parity
- excluded pulse/glitch behavior in every workflow
- dense overlapping-event acceptance near unmatched clusters
- sweep-boundary handling near sweep ends
- rise-time marker and decay parity
- analysis waveform/tau parity
- GUI options/dialog parity

### Not Ported

- MATLAB headless orchestration parity API
- preprocessing workflow
- target/noise comparison workflow
- simulation workflow
- optimization workflow
- error-bound workflow
- classification and SD statistics

## New Parity Harness Added

Files:

- `src/minis_python/matlab_filtering.py`
- `scripts/matlab_filter_trace_from_mat.m`
- `scripts/matlab_load_filter_trace_from_abf.m`
- `scripts/detect_with_matlab_filter.py`
- `scripts/matlab_detect_full_dump.m`
- `scripts/compare_matlab_filtered_detection.py`

The bridges call MATLAB through `matlab -batch` and pass traces through temporary `.mat` files. This avoids requiring MATLAB Engine for Python, which is version-sensitive and was not installed in the active Python environments during this audit.

Run:

```powershell
cd C:\Users\Cassandra\Documents\CODE\minis-python-port
.\.venv\Scripts\python.exe scripts\detect_with_matlab_filter.py --abf C:\Users\Cassandra\Documents\CODE\minis\p131c_0011_sw6-10.abf --minis-repo C:\Users\Cassandra\Documents\CODE\minis
```

Strict direct comparison:

```powershell
.\.venv\Scripts\python.exe scripts\compare_matlab_filtered_detection.py --abf C:\Users\Cassandra\Documents\CODE\minis\p131c_0011_sw6-10.abf --minis-repo C:\Users\Cassandra\Documents\CODE\minis
```

## Recommended Next Steps

1. Make MATLAB load+filter an explicit strict-parity backend option in the GUI and batch paths, with Python load plus MATLAB filtering and native SciPy filtering retained as fallback/comparison paths.
2. Extend the strict comparison harness to more ABFs, including down-going, voltage-clamp/current-channel, and multi-sweep edge cases.
3. Audit Python `pyabf` loading against MATLAB `loadABF.m`; raw trace differences of only `3e-5` can flip borderline threshold events.
4. Instrument any remaining MATLAB-load+filter mismatches on additional files around:
   - `16643.5 ms`
   - `33332.6 ms`
   - `50271.95 ms`
   - `67263.35 ms`
   - `83832.35 ms`
   - `83843.95 ms`
   - `83854.55 ms`
   - `40001.8 ms`
   - `79998.55 ms`
   - `99998.8 ms`
5. Return to native ABF loading and native filtering only after the detector is event-equivalent under MATLAB load+filter.

## Environment Notes

- MATLAB CLI was available at `C:\Program Files\MATLAB\R2025b\bin\matlab.exe`.
- Default Python 3.11 did not have `pyabf`, `matlab`, or `minisPy`.
- A local Python 3.10 virtual environment was created in `.venv` and installed with `pip install -e .`.
- MATLAB Engine for Python was not required for the new MATLAB filtering bridge.
