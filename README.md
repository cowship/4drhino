
# 4D Rhino Visualization

A real-time visualization system for four-dimensional geometry
using Rhino 7.

## Architecture

- `src/fourd`: Independent 4D mathematical engine
- `rhino_app`: Rhino 7 integration and rendering
- `tests`: Unit tests
- `examples`: Example 4D geometries

## Development Environment

- Python 3.14
- pytest
- Rhino 7
- IronPython 2.7 (embedded in Rhino 7)

## Getting Started

### Linux

Set up the virtual environment (creates `.venv` and installs pytest):

```bash
bash scripts/setup_dev.sh
```

Run tests:

```bash
.venv/bin/python -m pytest
```

### Windows

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Run tests:

```powershell
pytest
```

## Running in Rhino 7

Run scripts with the `_RunPythonScript` command (or open them in `_EditPythonScript`).
Replace `<repo>` with the path of this repository.

| Script | What it does |
|---|---|
| `<repo>\rhino_app\selfcheck.py` | Checks that the math engine works in Rhino's IronPython 2.7 |
| `<repo>\rhino_app\main.py` | Shows the rotating tesseract and opens the control panel. Run again to pause; run once more to rebuild from `CONFIG` and resume |
| `<repo>\rhino_app\clear.py` | Stops the animation, closes the panel and removes the drawing |

### Control panel

`main.py` opens a "4D Viewer" panel (turn off with `"show_panel": False`):

- **Play / Pause**, **Reset object**, **Reset observer**
- **Projection**: orthographic or perspective, and the perspective eye distance
- **Object rotation**: the plane and speed of the automatic rotation. Changing them while
  playing continues from the current pose instead of jumping
- **Object angles**: a fixed rotation of the tesseract in each of the six planes (degrees)
- **Observer angles**: turns the 4D observer around the tesseract's center in each of the
  six planes (degrees, in the observer's own axes). The object itself does not move;
  turning the observer by an angle looks like turning the object by the opposite angle

Panel changes apply to the running scene only. Re-running `main.py` after a pause rebuilds
the scene from `CONFIG`, so use the panel's Play button to resume without losing them.

The observer can also be set in `CONFIG`: `observer_angles` (degrees per plane) and
`observer_plane` / `observer_speed` for a continuous orbit.

Settings (projection, rotation plane, speed, colors, static frame, ...) go in the
`CONFIG` dict at the top of `rhino_app/main.py`. See `DEFAULT_CONFIG` in
`rhino_app/scene_config.py` for every option and its default.

The tesseract is drawn with a DisplayConduit, so no objects are added to the Rhino document.
