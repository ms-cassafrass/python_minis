# minis Python Migration Plan

This is the native-Python replacement strategy for the MATLAB `minis` app.

## Reference MATLAB components

- `source_code/minis.m`
  Main GUI workflow.
- `source_code/detectMinisStandalone.m`
  Detection entry point and orchestration.
- `source_code/detectMinis.m`
  Core detector and manual event editing logic.
- `source_code/filterMinis.m`
  Filtering and FFT-based stop-band workflow.
- `source_code/optimiseMinis.m`
  Simulation/optimisation workflow.

## Python target architecture

- `src/minis_python/models.py`
  Native data models for recordings, events, and settings.
- `src/minis_python/abf_io.py`
  ABF loading via `pyabf`.
- `src/minis_python/detector.py`
  Native detector utilities and event-edit operations.
- `src/minis_python/app.py`
  PySide6 GUI shell and interactive trace editor.

## Current implementation

- Native ABF loading
- Native GUI shell
- Native first-pass detector
- Native add/delete/baseline-adjust event editing
- Native stop-band filtering controls
- CSV export for event tables
- JSON save/load for settings
- Native average-waveform and rise-time summary views
- Simple batch detection workflow with summary CSV export
- MATLAB-style tab-delimited event-log export
- Richer event structure with rise-time mark and decay fields

## Next milestones

1. Port MATLAB smoothing and baseline logic more faithfully.
2. Tighten numerical parity of rise-time measurement and event feature extraction.
3. Add settings dialogs matching the MATLAB GUI sections.
4. Add MATLAB-compatible reduced/target/noise event-log variants.
5. Add spectrum view and richer filter workflow from `filterMinis.m`.
6. Port optimisation workflows only after detection parity is acceptable.

## Scope warning

This is not a full conversion yet. It is the first native slice that replaces:
- ABF loading
- trace viewing
- event overlay
- basic manual editing

The MATLAB app remains the behavior reference until the detector and analysis paths are ported in more detail.
