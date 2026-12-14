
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
| `<repo>\rhino_app\bake.py` | Turns the current frame into a sculpture: Rhino meshes and a GLB file (see below) |

### Control panel

`main.py` opens a "4D Viewer" panel (turn off with `"show_panel": False`):

- **Play / Pause**, **Reset object**, **Reset observer**
- **Shape**: tesseract, 5-cell, 16-cell, 24-cell, 600-cell, duoprism, hypersphere
  (and `custom` when `custom_shape` is set)
- **Display**: `projection` (4D -> 3D projection) or `section` (the 3D cross-section cut by
  the observer's hyperplane w = const). The **slice w** slider moves the hyperplane from
  -1 to +1 times the shape's circumradius
- **Projection**: orthographic or perspective, and the perspective eye distance
- **Object rotation**: the plane and speed of the automatic rotation. Changing them while
  playing continues from the current pose instead of jumping
- **Object angles**: a fixed rotation of the tesseract in each of the six planes (degrees)
- **Observer angles**: turns the 4D observer around the tesseract's center in each of the
  six planes (degrees, in the observer's own axes). The object itself does not move;
  turning the observer by an angle looks like turning the object by the opposite angle

Panel changes apply to the running scene only. Re-running `main.py` after a pause rebuilds
the scene from `CONFIG`, so use the panel's Play button to resume without losing them.

### Shapes and cross-sections

| Shape | Vertices | Edges | 2-faces |
|---|---|---|---|
| tesseract | 16 | 32 | 24 squares |
| 5-cell | 5 | 10 | 10 triangles |
| 16-cell | 8 | 24 | 32 triangles |
| 24-cell | 24 | 96 | 96 triangles |
| 600-cell | 120 | 720 | 1200 triangles |
| duoprism p-q (`duoprism_sides`) | pq | 2pq | pq squares + p q-gons + q p-gons |
| hypersphere | wireframe of 2-spheres at several w levels | | section is exact |

`size` is the circumradius of every shape. Cross-sections of convex shapes are computed from
their 2-faces, which are found automatically (`fourd.section.find_faces`). The 600-cell takes
a moment the first time its section is shown.

A user-defined shape is a JSON file (or dict) with `vertices`, optional `edges` (omitted:
connect the closest vertex pairs) and optional `convex` (false: the section shows only the
points where edges cross the hyperplane). See `examples/shapes/cubic_pyramid.json`:

```python
CONFIG = {"shape": "custom", "custom_shape": "examples/shapes/cubic_pyramid.json"}
```

The observer can also be set in `CONFIG`: `observer_angles` (degrees per plane) and
`observer_plane` / `observer_speed` for a continuous orbit.

Settings (projection, rotation plane, speed, colors, static frame, ...) go in the
`CONFIG` dict at the top of `rhino_app/main.py`. See `DEFAULT_CONFIG` in
`rhino_app/scene_config.py` for every option and its default.

The tesseract is drawn with a DisplayConduit, so no objects are added to the Rhino document.

### Sculpture: bake and export for VR

The **Sculpture** row of the panel (or `bake.py`) turns the frame on screen into real geometry:
every edge becomes a pipe and every vertex a sphere, colored like the viewport. In section
mode the cross-section polyhedron is also added as a translucent closed solid.

| Button | Result |
|---|---|
| **Bake to Rhino** | Mesh objects on a new sublayer of `4D Bake`, one mesh and one material per color, grouped. One Undo removes them |
| **Export GLB** | `exports/<shape>_<display>_<time>.glb` (glTF 2.0 binary, written without Rhino) |

Exported files are sized for VR: the longest side is `export_size` meters (default 1 m), the
shape is centered and stands on the floor (height 0). GLB is Y-up as glTF requires.

Viewing in VR: see [VR viewer](#vr-viewer-meta-quest) below. On a desktop, Blender
(File > Import > glTF) or Unity with glTFast also open GLB files.

Sculpture settings go in `CONFIG` too: `bake_tube_radius` and `bake_joint_radius`
(fractions of the shape's circumradius), `bake_segments` (smoothness), `bake_color_steps`
(how many depth-color materials), `bake_solid`, `bake_solid_opacity`, `export_size`,
`export_on_floor`, `export_folder`. `bake.py` has a `BAKE` dict to choose what it makes.

## VR viewer (Meta Quest)

`docs/index.html` is a WebXR viewer published with GitHub Pages at
**https://cowship.github.io/4drhino/**. It runs in the Meta Quest browser (tested target:
Quest 3S) and in any desktop browser as a 3D preview. It has two modes (tabs at the top):

- **실시간 4D** (live 4D, default): the shapes rotate in 4D in real time, like the Rhino
  animation. The browser computes rotation, projection and cross-sections every frame
  (`docs/fourd.js`, a JavaScript port of `src/fourd`). You can change the shape, rotation plane,
  speed, projection/section and section position, on the page or with the Quest controllers.
- **GLB 파일**: view a still sculpture exported from Rhino (see below).

Live 4D on the Quest:

1. In the Quest browser, open the viewer page (the **실시간 4D** tab is already selected)
2. Press **AR로 보기** (passthrough) or **VR로 보기**. The shape floats in front of you, and a
   guide panel showing the current state sits above the left controller

GLB file:

1. Copy a GLB from `exports/` to the headset: connect it to the PC with USB-C, allow data
   access in the headset, and copy the file into the Quest's `Download` folder
   (or upload it to a cloud drive and download it in the Quest browser)
2. In the Quest browser, open the viewer page, choose the **파일 (GLB·3DM)** tab and press
   **GLB · 3DM 열기** to pick the file, or choose one of the examples
3. Press **AR로 보기** (passthrough: the sculpture stands on your floor, about 1 m in front of
   you) or **VR로 보기**

Rhino `.3dm` files open directly too (no export needed; Rhino 7 has no GLB export without
a plugin). The viewer reads the file's first bytes, so a `.3dm` renamed to `.glb` also
works. It uses three.js `3DMLoader` with rhino3dm (about 2.5 MB of wasm from the jsDelivr
CDN, downloaded only the first time a 3dm is opened). Notes:

- Meshes show as-is. Surfaces/polysurfaces show only if the file was saved with render
  meshes (shaded view before saving; not *Save Small*); otherwise run `Mesh` in Rhino first.
- Rhino's Z-up becomes Y-up, and the model unit (mm, cm, in, …) is converted to meters.
- Big 3dm files (tens of MB, about a million triangles) can be too heavy for the Quest
  browser: reading them needs a lot of memory. Open the 3dm on a PC, press **GLB로 저장**
  in the file tab, and open that GLB on the Quest instead (it loads much faster). If the
  3dm reader crashes, the viewer now says so instead of loading forever, and the status
  line counts the seconds while it reads. Coarser render meshes in Rhino (or `ReduceMesh`)
  also help the headset keep a smooth frame rate.

Controls in the headset (both modes):

| Input | Action |
|---|---|
| Hold trigger (or pinch with hand tracking) and move | Grab, move and turn the sculpture |
| Hold both triggers and move hands apart/together | Scale |
| Right thumbstick left/right | Live 4D: turn the shape in place; file tab: turn your view |
| A / X | Put it back in front of you |
| B / Y | Original size |

Extra controls in the file tab (walking through a model, e.g. a room-sized 3dm):

| Input | Action |
|---|---|
| Left thumbstick | Walk in the direction you look (3 m/s) |
| Right thumbstick left/right | Turn your view: smooth (90°/s, default) or 30° snaps |
| Right thumbstick click | Smooth ↔ snap turning (also the **시선 돌리기** menu; remembered per browser) |
| Left thumbstick click | Walk ↔ run |
| Right thumbstick up/down | Move up/down |
| Left grip / right grip | Slower / faster (×1.5 per press) |

On a PC preview: W A S D (or arrow keys) move, Q / E down / up, Shift faster; mouse drag
looks around and the wheel zooms.

Walking speed is set by the **이동 속도** slider in the file tab (0.1 to about 32 m/s, at
the model's original size; shrinking the model in the headset slows walking by the same
factor). Opening a file sets it to about 1/8 of the model's largest side per second.
The sticks only work after **VR로 보기** / **AR로 보기**; on the plain Quest browser page the
sticks scroll (zoom) the page instead.

Extra controls in live 4D:

| Input | Action |
|---|---|
| Left thumbstick left/right | Turn the shape in 4D by hand (in the current rotation plane) |
| Left thumbstick click | Next rotation plane (xw → yw → zw → xy → xz → yz) |
| Left thumbstick up/down | Section position (section view) / 4D eye distance (perspective) |
| Left grip | Next shape |
| Right thumbstick up/down | Rotation speed |
| Right thumbstick click | Projection ↔ section |
| Right grip | Pause / play |

The live shapes (vertices, edges and 2-faces) are in `docs/shapes.json`, made by
`scripts/make_live_shapes.py` (`tests/test_live_shapes.py` checks it is up to date).
`scripts/check_live_js.py` runs `fourd.js` in headless Chromium and checks that its frames
match Python `Scene.frame()` (needs `pip install playwright` and
`python -m playwright install chromium`).

The example GLBs in `docs/samples/` are made by `scripts/make_samples.py`.
To try the viewer locally on a PC: `python -m http.server -d docs` and open
http://localhost:8000 (WebXR in the headset needs the https Pages address).

