"""
rhino_app 테스트.

Rhino가 없는 환경에서 실행하므로 Rhino, System.Drawing, scriptcontext, Eto.Forms를
흉내 낸 가짜 모듈을 sys.modules에 넣고 main.py / clear.py의 흐름을 검증한다.
실제 Rhino 화면 확인은 Rhino 7에서 직접 해야 한다.
"""
import importlib
import math
import sys
import types

import pytest


# ---------------------------------------------------------------- 가짜 모듈

class FakeEvent(object):
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def __isub__(self, handler):
        self.handlers.remove(handler)
        return self

    def fire(self, *args):
        for h in list(self.handlers):
            h(*args)


class FakePoint3d(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class FakeLine(object):
    def __init__(self, a, b):
        self.From, self.To = a, b


class FakeBoundingBox(object):
    def __init__(self, lower=None, upper=None):
        self.Min, self.Max = lower, upper

    @property
    def IsValid(self):
        return self.Min is not None


FakeBoundingBox.Empty = FakeBoundingBox()


class FakeConduit(object):
    def __init__(self):
        self.Enabled = False


class FakeUITimer(object):
    instances = []

    def __init__(self):
        self.Interval = None
        self.Elapsed = FakeEvent()
        self.started = False
        FakeUITimer.instances.append(self)

    def Start(self):
        self.started = True

    def Stop(self):
        self.started = False


class FakeControl(object):
    """Eto 컨트롤 흉내: 속성은 자유롭게 설정, 이벤트는 FakeEvent."""
    EVENTS = ("Click", "ValueChanged", "SelectedIndexChanged", "Closed")

    def __init__(self):
        for name in self.EVENTS:
            setattr(self, name, FakeEvent())
        self.Enabled = True


class FakeSlider(FakeControl):
    def __init__(self):
        FakeControl.__init__(self)
        self._value = 0
        self.MinValue, self.MaxValue = 0, 100

    @property
    def Value(self):
        return self._value

    @Value.setter
    def Value(self, value):
        # 실제 Eto처럼 값이 바뀌면 ValueChanged를 부른다
        changed = value != self._value
        self._value = value
        if changed:
            self.ValueChanged.fire(self, None)

    def drag(self, value):
        self.Value = value


class FakeDropDown(FakeControl):
    def __init__(self):
        FakeControl.__init__(self)
        self._index = -1
        self.DataStore = []

    @property
    def SelectedIndex(self):
        return self._index

    @SelectedIndex.setter
    def SelectedIndex(self, value):
        changed = value != self._index
        self._index = value
        if changed:
            self.SelectedIndexChanged.fire(self, None)


class FakeLayout(object):
    def __init__(self):
        self.rows = []

    def AddRow(self, *controls):
        self.rows.append(controls)


class FakeForm(FakeControl):
    instances = []

    def __init__(self):
        FakeControl.__init__(self)
        self.shown = False
        self.closed = False
        FakeForm.instances.append(self)

    def Show(self):
        self.shown = True

    def Close(self):
        self.closed = True
        self.Closed.fire(self, None)


class FakeDisplay(object):
    def __init__(self):
        self.lines = []
        self.points = []

    def DrawLine(self, line, color, thickness):
        self.lines.append((line, color, thickness))

    def DrawPoint(self, point, style, radius, color):
        self.points.append((point, style, radius, color))


class FakeDrawArgs(object):
    def __init__(self):
        self.Display = FakeDisplay()
        self.included = []

    def IncludeBoundingBox(self, bbox):
        self.included.append(bbox)


@pytest.fixture
def rhino(monkeypatch):
    """가짜 Rhino 환경을 설치하고, 테스트 후 모듈 캐시를 원래대로 되돌린다."""
    saved_modules = dict(sys.modules)
    saved_path = list(sys.path)

    state = types.SimpleNamespace(redraws=0, zooms=[])

    rhino_mod = types.ModuleType("Rhino")
    rhino_mod.Geometry = types.SimpleNamespace(Point3d=FakePoint3d, Line=FakeLine, BoundingBox=FakeBoundingBox)
    rhino_mod.Display = types.SimpleNamespace(
        DisplayConduit=FakeConduit,
        PointStyle=types.SimpleNamespace(Simple="Simple", RoundSimple="RoundSimple"))

    drawing = types.ModuleType("System.Drawing")
    drawing.Color = types.SimpleNamespace(FromArgb=lambda r, g, b: (r, g, b))
    system = types.ModuleType("System")
    system.Drawing = drawing

    viewport = types.SimpleNamespace(ZoomBoundingBox=lambda bbox: state.zooms.append(bbox))
    view = types.SimpleNamespace(ActiveViewport=viewport, Redraw=lambda: None)

    def redraw():
        state.redraws += 1

    sc = types.ModuleType("scriptcontext")
    sc.sticky = {}
    sc.doc = types.SimpleNamespace(Views=types.SimpleNamespace(Redraw=redraw, ActiveView=view))

    eto = types.ModuleType("Eto")
    eto_forms = types.ModuleType("Eto.Forms")
    eto_forms.UITimer = FakeUITimer
    eto_forms.Form = FakeForm
    eto_forms.DynamicLayout = FakeLayout
    eto_forms.Label = FakeControl
    eto_forms.Button = FakeControl
    eto_forms.Slider = FakeSlider
    eto_forms.DropDown = FakeDropDown
    eto.Forms = eto_forms
    eto_drawing = types.ModuleType("Eto.Drawing")
    eto_drawing.Size = lambda w, h: (w, h)
    eto_drawing.Padding = lambda p: p
    eto.Drawing = eto_drawing
    FakeUITimer.instances = []
    FakeForm.instances = []
    rhino_mod.UI = types.SimpleNamespace(RhinoEtoApp=types.SimpleNamespace(MainWindow="main-window"))

    for name, module in (("Rhino", rhino_mod), ("System", system), ("System.Drawing", drawing),
                         ("scriptcontext", sc), ("Eto", eto), ("Eto.Forms", eto_forms),
                         ("Eto.Drawing", eto_drawing)):
        monkeypatch.setitem(sys.modules, name, module)

    state.sticky = sc.sticky
    yield state

    sys.modules.clear()
    sys.modules.update(saved_modules)
    sys.path[:] = saved_path


def load_script(name):
    module = importlib.import_module("rhino_app." + name)
    return importlib.reload(module)


def run_main(config=None):
    main = load_script("main")
    if config is not None:
        main.CONFIG = config
    main.main()
    return main


def tick(timer):
    timer.Elapsed.fire(timer, None)


# ---------------------------------------------------------------- scene_config (순수 Python)

def test_merged_config_rejects_unknown_keys():
    from rhino_app import scene_config
    assert scene_config.merged_config({"speed": 1.0})["speed"] == 1.0
    with pytest.raises(KeyError):
        scene_config.merged_config({"sped": 1.0})


def test_build_scene_projection_modes():
    from fourd.projection import OrthographicProjection, PerspectiveProjection
    from rhino_app import scene_config
    ortho = scene_config.build_scene(scene_config.merged_config())
    assert isinstance(ortho.projection, OrthographicProjection)
    persp = scene_config.build_scene(scene_config.merged_config({"projection": "perspective", "eye_distance": 5}))
    assert isinstance(persp.projection, PerspectiveProjection)
    assert persp.projection.eye_distance == 5
    with pytest.raises(ValueError):
        scene_config.build_scene(scene_config.merged_config({"projection": "fisheye"}))


def test_default_scene_is_the_prototype():
    from rhino_app import scene_config
    frame = scene_config.build_scene(scene_config.merged_config()).frame(0.5)
    assert len(frame.lines) == 32 and len(frame.points) == 16


def test_motion_bounds_cover_every_frame():
    from rhino_app import scene_config
    scene = scene_config.build_scene(scene_config.merged_config({"speed": 0.7, "speed2": 0.3}))
    lower, upper = scene_config.motion_bounds(scene)
    # 직교 투영에서 테서랙트(반지름 2, 배율 10)가 차지할 수 있는 범위를 넘지 않는다
    assert all(-20 - 1e-9 <= c <= 20 + 1e-9 for c in lower + upper)
    # 회전 중 가장 멀리 간 x는 정지 프레임보다 넓다
    still = scene.frame(0.0).bounds()
    assert upper[0] >= still[1][0]


def test_motion_bounds_without_rotation():
    from rhino_app import scene_config
    scene = scene_config.build_scene(scene_config.merged_config({"speed": 0.0}))
    assert scene_config.motion_bounds(scene) == scene.frame(0.0).bounds()


# ---------------------------------------------------------------- main.py / clear.py 흐름

def test_first_run_starts_animation(rhino):
    run_main()
    conduit = rhino.sticky["fourd.conduit"]
    animator = rhino.sticky["fourd.animator"]
    assert conduit.Enabled
    assert animator.running
    assert len(conduit.lines) == 32 and len(conduit.points) == 16
    assert len(rhino.zooms) == 1 and rhino.zooms[0].IsValid
    timer = FakeUITimer.instances[-1]
    assert timer.started and timer.Interval == pytest.approx(1 / 30.0)


def test_tick_advances_time_and_redraws(rhino, monkeypatch):
    run_main()
    animator = rhino.sticky["fourd.animator"]
    conduit = rhino.sticky["fourd.conduit"]
    before_lines = [(l.From.X, l.To.X) for l, _ in conduit.lines]
    before_redraws = rhino.redraws

    controller = sys.modules["rhino_app.controller"]
    clock = [animator._last]
    monkeypatch.setattr(controller.time, "time", lambda: clock[0])
    clock[0] += 0.05
    tick(FakeUITimer.instances[-1])

    assert animator.t == pytest.approx(0.55)
    assert rhino.redraws == before_redraws + 1
    assert [(l.From.X, l.To.X) for l, _ in conduit.lines] != before_lines

    # Rhino가 오래 멈췄다 돌아와도 한 프레임에 MAX_STEP 이상 진행하지 않는다
    clock[0] += 5.0
    tick(FakeUITimer.instances[-1])
    assert animator.t == pytest.approx(0.55 + controller.MAX_STEP)


def test_second_run_pauses_third_run_resumes(rhino):
    run_main()
    first = rhino.sticky["fourd.animator"]
    first.t = 3.0

    run_main()
    assert not first.running
    assert not FakeUITimer.instances[-1].started
    assert FakeUITimer.instances[-1].Elapsed.handlers == []

    run_main({"projection": "perspective"})
    resumed = rhino.sticky["fourd.animator"]
    assert resumed is not first
    assert resumed.running and resumed.t == pytest.approx(3.0)
    # 이전 conduit는 꺼지고 새 conduit 하나만 켜진다
    assert rhino.sticky["fourd.conduit"].Enabled
    # 화면 맞춤은 처음 한 번만
    assert len(rhino.zooms) == 1


def test_static_mode(rhino):
    run_main({"animate": False, "start_time": 1.25})
    animator = rhino.sticky["fourd.animator"]
    assert not animator.running
    assert animator.t == 1.25
    assert rhino.sticky["fourd.conduit"].Enabled
    # 정지 화면 모드에서는 다시 실행하면 설정한 시각으로 다시 그린다
    run_main({"animate": False, "start_time": 2.0})
    assert rhino.sticky["fourd.animator"].t == 2.0


def test_clear(rhino):
    run_main()
    conduit = rhino.sticky["fourd.conduit"]
    animator = rhino.sticky["fourd.animator"]
    load_script("clear").main()
    assert not conduit.Enabled
    assert not animator.running
    assert "fourd.conduit" not in rhino.sticky and "fourd.animator" not in rhino.sticky


def test_conduit_draws_frame(rhino):
    run_main({"line_thickness": 3, "point_radius": 6})
    conduit = rhino.sticky["fourd.conduit"]

    args = FakeDrawArgs()
    conduit.CalculateBoundingBox(args)
    assert len(args.included) == 1

    conduit.PostDrawObjects(args)
    assert len(args.Display.lines) == 32
    assert all(thickness == 3 for _, _, thickness in args.Display.lines)
    assert len(args.Display.points) == 16
    assert all(style == "RoundSimple" and radius == 6 for _, style, radius, _ in args.Display.points)


def test_conduit_disables_itself_on_draw_error(rhino, capsys):
    run_main()
    conduit = rhino.sticky["fourd.conduit"]

    class BrokenDisplay(object):
        def DrawLine(self, *args):
            raise RuntimeError("boom")

    args = FakeDrawArgs()
    args.Display = BrokenDisplay()
    conduit.PostDrawObjects(args)
    conduit.PostDrawObjects(args)
    assert not conduit.Enabled
    assert capsys.readouterr().out.count("fourd renderer error") == 1


def test_animation_stops_on_frame_error(rhino, capsys):
    run_main()
    animator = rhino.sticky["fourd.animator"]

    def broken(t):
        raise RuntimeError("bad frame")

    animator.scene.frame = broken
    tick(FakeUITimer.instances[-1])
    assert not animator.running
    assert "fourd animation stopped by error: bad frame" in capsys.readouterr().out


def test_invalid_config_does_not_leave_half_state(rhino):
    with pytest.raises(ValueError):
        run_main({"projection": "fisheye"})
    assert "fourd.conduit" not in rhino.sticky
    assert "fourd.animator" not in rhino.sticky


def test_invalid_config_keeps_paused_scene(rhino):
    run_main()
    run_main()  # 일시정지
    paused = rhino.sticky["fourd.animator"]
    conduit = rhino.sticky["fourd.conduit"]
    with pytest.raises(ValueError):
        run_main({"projection": "fisheye"})
    assert rhino.sticky["fourd.animator"] is paused
    assert rhino.sticky["fourd.conduit"] is conduit and conduit.Enabled


# 재생 중에 정지 화면 모드로 바꾸고 실행하면 일시정지가 아니라 정지 화면을 그린다
def test_switch_from_playing_to_static(rhino, capsys):
    run_main()
    playing = rhino.sticky["fourd.animator"]
    playing.t = 4.0
    run_main({"animate": False, "start_time": 1.0})
    assert not playing.running
    static = rhino.sticky["fourd.animator"]
    assert static is not playing
    assert not static.running and static.t == 1.0
    out = capsys.readouterr().out
    assert "static frame at t = 1.0" in out and "paused" not in out


# ---------------------------------------------------------------- scene_config: 관찰자 설정

def test_config_observer_and_object_angles():
    import math as _m
    from fourd.camera import Camera4D
    from fourd.rotation import Rotation4D
    from rhino_app import scene_config
    scene = scene_config.build_scene(scene_config.merged_config(
        {"observer_angles": {"zw": 90}, "object_angles": {"xy": 45}}))
    expected = Camera4D.from_plane_angles({"zw": _m.pi / 2})
    for row, exp in zip(scene.camera.orientation.data, expected.orientation.data):
        assert row == pytest.approx(exp)
    manual = Rotation4D.coordinate_plane("xy", _m.pi / 4).get_rotation_matrix()
    for row, exp in zip(scene.object_orientation.data, manual.data):
        assert row == pytest.approx(exp)
    assert scene.camera_motion is None


def test_config_observer_motion():
    from rhino_app import scene_config
    scene = scene_config.build_scene(scene_config.merged_config({"observer_speed": 0.4, "observer_plane": "yw"}))
    assert scene.camera_motion.speed1 == 0.4
    bounds = scene_config.motion_bounds(scene)
    assert bounds is not None


def test_config_invalid_angles():
    from rhino_app import scene_config
    with pytest.raises(ValueError):
        scene_config.build_scene(scene_config.merged_config({"observer_angles": {"wq": 10}}))
    with pytest.raises(TypeError):
        scene_config.build_scene(scene_config.merged_config({"object_angles": {"xw": "10"}}))
    with pytest.raises(ValueError):
        scene_config.build_scene(scene_config.merged_config({"observer_plane": "ww"}))


# ---------------------------------------------------------------- controls (순수 Python)

def _controls(overrides=None):
    from rhino_app import controls, scene_config
    config = scene_config.merged_config(overrides)
    scene = scene_config.build_scene(config)
    return scene, controls.ViewControls(scene, config)


def _vertices(scene, t):
    return [v.data for v in scene.posed_polytope(t).vertices]


def test_controls_motion_change_is_continuous():
    scene, c = _controls({"speed": 0.8, "object_angles": {"yz": 20}})
    before = _vertices(scene, 1.7)
    c.set_motion(1.7, plane="yw", speed=-0.5)
    after = _vertices(scene, 1.7)
    for a, b in zip(before, after):
        assert a == pytest.approx(b)
    # 이후에는 새 평면/속도로 돈다
    assert scene.motion.start_time == 1.7 and scene.motion.speed1 == -0.5
    assert c.motion_plane == "yw"


def test_controls_object_angle_slider():
    from fourd.rotation import Rotation4D
    scene, c = _controls({"speed": 0.0})
    c.set_object_angle("xw", 90)
    expected = Rotation4D.coordinate_plane("xw", math.pi / 2).get_rotation_matrix()
    for row, exp in zip(scene.object_orientation.data, expected.data):
        assert row == pytest.approx(exp, abs=1e-12)


def test_controls_reset_object():
    scene, c = _controls({"speed": 1.0})
    c.set_object_angle("xy", 30)
    c.set_motion(2.0, speed=0.5)
    c.reset_object(3.0)
    assert all(a == 0 for a in c.object_angles.values())
    # 시각 3.0에서 처음 모습
    from rhino_app import scene_config
    fresh = scene_config.build_scene(scene_config.merged_config({"speed": 0.0}))
    for a, b in zip(_vertices(scene, 3.0), _vertices(fresh, 0.0)):
        assert a == pytest.approx(b)


def test_controls_observer_does_not_move_object():
    scene, c = _controls()
    before = _vertices(scene, 0.9)
    c.set_observer_angle("zw", 60)
    assert _vertices(scene, 0.9) == before
    assert scene.camera.orientation.data != [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    c.reset_observer()
    for row, exp in zip(scene.camera.orientation.data, [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]):
        assert row == pytest.approx(exp)


def test_controls_projection():
    from fourd.projection import OrthographicProjection, PerspectiveProjection
    scene, c = _controls()
    c.set_projection(mode="perspective")
    assert isinstance(scene.projection, PerspectiveProjection)
    c.set_projection(eye_distance=6.5)
    assert scene.projection.eye_distance == 6.5
    c.set_projection(mode="orthographic")
    assert isinstance(scene.projection, OrthographicProjection)
    assert c.eye_distance == 6.5
    with pytest.raises(ValueError):
        c.set_projection(mode="fisheye")
    with pytest.raises(ValueError):
        c.set_projection(mode="perspective", eye_distance=-1)
    assert c.projection_mode == "orthographic"   # 실패하면 바뀌지 않는다


def test_controls_invalid():
    _, c = _controls()
    with pytest.raises(ValueError):
        c.set_object_angle("ww", 1)
    with pytest.raises(TypeError):
        c.set_observer_angle("xw", "1")
    with pytest.raises(ValueError):
        c.set_motion(0.0, plane="qq")


# ---------------------------------------------------------------- panel (가짜 Eto)

def _panel(rhino):
    return rhino.sticky["fourd.panel"]


def test_first_run_opens_panel(rhino):
    run_main()
    panel = _panel(rhino)
    assert panel.form.shown and panel.form.Owner == "main-window"
    assert panel.play_button.Text == "Pause"
    assert set(panel.object_sliders) == set(panel.observer_sliders) == {"xy", "xz", "xw", "yz", "yw", "zw"}


def test_panel_disabled_by_config(rhino):
    run_main({"show_panel": False})
    assert "fourd.panel" not in rhino.sticky


def test_panel_play_pause(rhino):
    run_main()
    panel = _panel(rhino)
    animator = rhino.sticky["fourd.animator"]
    panel.play_button.Click.fire(panel.play_button, None)
    assert not animator.running and panel.play_button.Text == "Play"
    panel.play_button.Click.fire(panel.play_button, None)
    assert animator.running and panel.play_button.Text == "Pause"


def test_rerun_pause_updates_panel(rhino):
    run_main()
    run_main()
    assert _panel(rhino).play_button.Text == "Play"


def test_panel_observer_slider_redraws_when_paused(rhino):
    run_main({"animate": False})
    panel = _panel(rhino)
    conduit = rhino.sticky["fourd.conduit"]
    before = [(l.From.X, l.From.Y, l.From.Z) for l, _ in conduit.lines]
    redraws = rhino.redraws
    slider, label = panel.observer_sliders["xw"]
    slider.drag(90)
    after = [(l.From.X, l.From.Y, l.From.Z) for l, _ in conduit.lines]
    assert rhino.redraws > redraws
    assert before != after
    assert label.Text == "90"
    assert panel.controls.observer_angles["xw"] == 90


def test_panel_projection_and_eye(rhino):
    run_main()
    panel = _panel(rhino)
    scene = rhino.sticky["fourd.animator"].scene
    assert not panel.eye_slider.Enabled
    panel.projection_dropdown.SelectedIndex = 1
    # main.py가 모듈 캐시를 지우므로 isinstance 대신 클래스 이름으로 확인
    assert type(scene.projection).__name__ == "PerspectiveProjection"
    assert panel.eye_slider.Enabled
    panel.eye_slider.drag(80)
    assert scene.projection.eye_distance == pytest.approx(8.0)
    assert panel.eye_label.Text == "8.0"


def test_panel_motion_controls(rhino):
    run_main()
    panel = _panel(rhino)
    scene = rhino.sticky["fourd.animator"].scene
    panel.motion_dropdown.SelectedIndex = 0     # xy
    assert panel.controls.motion_plane == "xy"
    panel.speed_slider.drag(-150)
    assert scene.motion.speed1 == pytest.approx(-1.5)
    assert panel.speed_label.Text == "-1.50"


def test_panel_reset_buttons(rhino):
    run_main({"animate": False})
    panel = _panel(rhino)
    panel.object_sliders["xy"][0].drag(40)
    panel.observer_sliders["yw"][0].drag(-30)
    for row in panel.form.Content.rows:
        for control in row:
            if getattr(control, "Text", None) in ("Reset object", "Reset observer"):
                control.Click.fire(control, None)
    assert panel.object_sliders["xy"][0].Value == 0
    assert panel.observer_sliders["yw"][0].Value == 0
    assert all(a == 0 for a in panel.controls.object_angles.values())
    assert all(a == 0 for a in panel.controls.observer_angles.values())


def test_panel_error_is_reported_once(rhino, capsys):
    run_main({"animate": False})
    panel = _panel(rhino)

    def boom(*args, **kwargs):
        raise RuntimeError("bad")
    panel.controls.set_projection = boom
    panel.eye_slider.drag(50)
    panel.eye_slider.drag(60)
    assert capsys.readouterr().out.count("fourd panel error: bad") == 1


def test_rebuild_and_clear_close_panel(rhino):
    run_main()
    first = _panel(rhino)
    run_main()          # 일시정지: 패널 유지
    assert _panel(rhino) is first and not first.form.closed
    run_main()          # 다시 만들기: 새 패널
    assert first.form.closed and _panel(rhino) is not first
    second = _panel(rhino)
    load_script("clear").main()
    assert second.form.closed and "fourd.panel" not in rhino.sticky


def test_user_closing_panel_forgets_it(rhino):
    run_main()
    panel = _panel(rhino)
    panel.form.Close()
    assert "fourd.panel" not in rhino.sticky


# ---------------------------------------------------------------- Phase 5: 도형, 단면

def test_config_shapes():
    from rhino_app import scene_config
    for name in ("5-cell", "16-cell", "24-cell", "duoprism", "hypersphere"):
        scene = scene_config.build_scene(scene_config.merged_config({"shape": name}))
        assert scene.radius == pytest.approx(2.0)
        assert scene.frame(0.3).lines
    scene = scene_config.build_scene(scene_config.merged_config({"shape": "duoprism", "duoprism_sides": [5, 6]}))
    assert scene.polytope.vertex_count() == 30
    with pytest.raises(ValueError):
        scene_config.build_scene(scene_config.merged_config({"shape": "cube"}))
    with pytest.raises(ValueError):
        scene_config.build_scene(scene_config.merged_config({"shape": "custom"}))


def test_config_custom_shape_file_and_dict():
    from rhino_app import scene_config
    scene = scene_config.build_scene(scene_config.merged_config(
        {"shape": "custom", "custom_shape": "examples/shapes/cubic_pyramid.json"}))
    assert scene.polytope.edge_count() == 20
    scene = scene_config.build_scene(scene_config.merged_config(
        {"shape": "custom", "custom_shape": {"vertices": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]}}))
    assert scene.polytope.edge_count() == 6
    # 관찰자는 도형 중심을 바라본다
    assert scene.camera.target.data == pytest.approx([0.25] * 4)


def test_config_section_display():
    from rhino_app import scene_config
    scene = scene_config.build_scene(scene_config.merged_config(
        {"display": "section", "section_offset": 0.5, "speed": 0.0}))
    assert scene.section_offset == pytest.approx(1.0)       # 0.5 * 외접 반지름 2
    assert len(scene.frame(0.0).lines) == 12                 # w = 1: 테서랙트의 칸 = 정육면체
    assert scene_config.build_scene(scene_config.merged_config()).section_offset is None
    with pytest.raises(ValueError):
        scene_config.build_scene(scene_config.merged_config({"display": "slice"}))


def test_controls_shape_and_section():
    from rhino_app import controls, scene_config
    config = scene_config.merged_config({"custom_shape": "examples/shapes/cubic_pyramid.json"})
    scene = scene_config.build_scene(config)
    c = controls.ViewControls(scene, config)
    assert c.shape_names[-1] == "custom"
    c.set_display(mode="section", fraction=0.25)
    assert scene.section_offset == pytest.approx(0.5)
    c.set_shape("16-cell")
    assert scene.polytope.vertex_count() == 8
    assert scene.section_offset == pytest.approx(0.5)
    c.set_shape("custom")
    assert scene.camera.target.data == pytest.approx(scene.pivot.data)
    assert scene.section_offset == pytest.approx(0.25 * scene.radius)
    c.set_display(mode="projection")
    assert scene.section_offset is None
    with pytest.raises(ValueError):
        c.set_shape("120-cell")
    with pytest.raises(ValueError):
        c.set_display(mode="slice")
    assert c.display == "projection"


def test_panel_shape_and_section(rhino):
    run_main({"animate": False})
    panel = _panel(rhino)
    conduit = rhino.sticky["fourd.conduit"]
    scene = rhino.sticky["fourd.animator"].scene
    assert not panel.section_slider.Enabled
    panel.shape_dropdown.SelectedIndex = panel.controls.shape_names.index("16-cell")
    assert len(conduit.lines) == 24
    panel.display_dropdown.SelectedIndex = 1
    assert panel.section_slider.Enabled
    assert scene.display == "section"
    assert len(conduit.lines) > 0
    panel.section_slider.drag(100)
    assert panel.section_label.Text == "+1.00"
    panel.section_slider.drag(-30)
    assert scene.section_offset == pytest.approx(-0.3 * scene.radius)
    panel.display_dropdown.SelectedIndex = 0
    assert scene.display == "projection" and not panel.section_slider.Enabled


def test_first_run_with_hypersphere(rhino):
    run_main({"shape": "hypersphere"})
    conduit = rhino.sticky["fourd.conduit"]
    assert len(conduit.lines) > 100 and conduit.points == []
