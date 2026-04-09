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
cd C:\Users\Cassandra\Documents\CODE\minis\python_port
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

## Run

```powershell
cd C:\Users\Cassandra\Documents\CODE\minis\python_port
.\.venv\Scripts\Activate.ps1
minis-python
```

## Why this exists

The MATLAB app is the reference implementation, but the long-term migration path is:

1. Recreate the data model in Python.
2. Recreate the trace viewer and manual editor in Python.
3. Port the detector and filtering pipeline incrementally.
4. Port advanced workflows after the core viewer/detector is stable.
