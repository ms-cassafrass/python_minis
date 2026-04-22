# minis Python Port

This directory is the start of a native Python replacement for the MATLAB `minis` GUI.

Current scope:
- Load ABF files with `pyabf`
- Display the trace in a Python GUI
- Run a first-pass native detector on raw or filtered traces
- Add, delete, and baseline-adjust events interactively
- Export events to CSV
- Save and load settings as JSON
- Compute average-waveform and rise-time summaries
- Run simple multi-file batch detection and save summary CSV
- Export a MATLAB-style tab-delimited event log
- Choose 10-90% or 20-80% rise-time measurement
- Keep detection settings in Python data models

Not yet ported:
- Full MATLAB-equivalent detection logic
- Full options dialogs and workflow screens
- Optimisation and simulation pipelines
- MATLAB-style waveform/rise-time analyses

## Install

```powershell
cd C:\Users\Cassandra\Documents\CODE\minis-python-port
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

## Run

```powershell
cd C:\Users\Cassandra\Documents\CODE\minis-python-port
.\.venv\Scripts\Activate.ps1
minis-python
```

The GUI defaults to the strict parity backend: MATLAB `loadABF.m` plus
MATLAB `filterMinis.m`, followed by Python detection. Keep the MATLAB minis
repo field pointed at `C:\Users\Cassandra\Documents\CODE\minis` unless that
reference repo moves.

## MATLAB-filtered parity run

When MATLAB is installed, the Python detector can be tested on traces loaded
with MATLAB `loadABF.m` and filtered by the reference MATLAB `filterMinis.m`
implementation:

```powershell
cd C:\Users\Cassandra\Documents\CODE\minis-python-port
.\.venv\Scripts\python.exe scripts\detect_with_matlab_filter.py --abf C:\Users\Cassandra\Documents\CODE\minis\p131c_0011_sw6-10.abf --minis-repo C:\Users\Cassandra\Documents\CODE\minis
```

To compare directly against MATLAB `detectMinis.m`:

```powershell
.\.venv\Scripts\python.exe scripts\compare_matlab_filtered_detection.py --abf C:\Users\Cassandra\Documents\CODE\minis\p131c_0011_sw6-10.abf --minis-repo C:\Users\Cassandra\Documents\CODE\minis
```

## Why this exists

The MATLAB app is the reference implementation, but the long-term migration path is:

1. Recreate the data model in Python.
2. Recreate the trace viewer and manual editor in Python.
3. Port the detector and filtering pipeline incrementally.
4. Port advanced workflows after the core viewer/detector is stable.
