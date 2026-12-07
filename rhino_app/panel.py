# -*- coding: utf-8 -*-
"""
Eto 조작 패널 (Rhino 7).

  - 재생/일시정지
  - 도형 종류, 표시 방식(투영/단면)과 단면 위치
  - 투영 방식(직교/원근)과 원근 투영의 눈 거리
  - 도형: 자동 회전 평면과 각속도, 여섯 평면의 수동 방향 슬라이더
  - 관찰자: 여섯 평면의 방향 슬라이더 (도형 중심 주위)

위젯은 rhino_app.controls.ViewControls에 연결만 하고 계산은 하지 않는다.
패널은 scriptcontext.sticky에 보관하여 main.py를 다시 실행하거나 clear.py로 지울 때 닫는다.
"""
from __future__ import print_function

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino
import scriptcontext as sc

from fourd.rotation import PLANES
from rhino_app import baker
from rhino_app.controls import PROJECTION_MODES
from rhino_app.scene_config import DISPLAY_MODES

STICKY_KEY = "fourd.panel"

ANGLE_RANGE = 180          # 방향 슬라이더: -180 ~ 180 도
SPEED_STEPS = 100          # 각속도 슬라이더 1칸 = 0.01 rad/s
SPEED_RANGE = 3.0          # 각속도 슬라이더: -3 ~ 3 rad/s
EYE_STEPS = 10             # 눈 거리 슬라이더 1칸 = 0.1
EYE_MIN, EYE_MAX = 1.5, 12.0
SECTION_STEPS = 100        # 단면 위치 슬라이더 1칸 = 외접 반지름의 1%
SLIDER_WIDTH = 220


def _label(text, width=None):
    label = forms.Label()
    label.Text = text
    if width is not None:
        label.Width = width
    return label


def _button(text, handler):
    button = forms.Button()
    button.Text = text
    button.Click += handler
    return button


def _slider(minimum, maximum, value, handler):
    slider = forms.Slider()
    slider.MinValue = minimum
    slider.MaxValue = maximum
    slider.Value = int(round(max(minimum, min(maximum, value))))
    slider.Width = SLIDER_WIDTH
    slider.ValueChanged += handler
    return slider


def _dropdown(items, selected, handler):
    dropdown = forms.DropDown()
    dropdown.DataStore = list(items)
    dropdown.SelectedIndex = list(items).index(selected)
    dropdown.SelectedIndexChanged += handler
    return dropdown


class ControlPanel(object):

    def __init__(self, animator, controls):
        self.animator = animator
        self.controls = controls
        self._error_reported = False

        layout = forms.DynamicLayout()
        layout.Spacing = drawing.Size(6, 4)
        layout.Padding = drawing.Padding(10)

        # 재생
        self.play_button = _button(self._play_text(), self._guard(self._on_play))
        layout.AddRow(self.play_button, _button("Reset object", self._guard(self._on_reset_object)),
                      _button("Reset observer", self._guard(self._on_reset_observer)))

        # 도형, 표시 방식
        layout.AddRow(_label("Shape"))
        self.shape_dropdown = _dropdown(controls.shape_names, controls.shape, self._guard(self._on_shape))
        layout.AddRow(_label("shape", 60), self.shape_dropdown)
        self.display_dropdown = _dropdown(DISPLAY_MODES, controls.display, self._guard(self._on_display))
        layout.AddRow(_label("display", 60), self.display_dropdown)
        self.section_label = _label("", 60)
        self.section_slider = _slider(-SECTION_STEPS, SECTION_STEPS, controls.section_fraction * SECTION_STEPS,
                                      self._guard(self._on_section))
        self.section_slider.Enabled = controls.display == "section"
        layout.AddRow(_label("slice w", 60), self.section_slider, self.section_label)

        # 투영
        layout.AddRow(_label("Projection"))
        self.projection_dropdown = _dropdown(PROJECTION_MODES, controls.projection_mode,
                                             self._guard(self._on_projection))
        layout.AddRow(_label("mode", 60), self.projection_dropdown)
        self.eye_label = _label("", 60)
        self.eye_slider = _slider(int(EYE_MIN * EYE_STEPS), int(EYE_MAX * EYE_STEPS),
                                  controls.eye_distance * EYE_STEPS, self._guard(self._on_eye))
        self.eye_slider.Enabled = controls.projection_mode == "perspective"
        layout.AddRow(_label("eye w", 60), self.eye_slider, self.eye_label)

        # 도형 자동 회전
        layout.AddRow(_label("Object rotation"))
        self.motion_dropdown = _dropdown(PLANES, controls.motion_plane, self._guard(self._on_motion_plane))
        layout.AddRow(_label("plane", 60), self.motion_dropdown)
        self.speed_label = _label("", 60)
        self.speed_slider = _slider(-int(SPEED_RANGE * SPEED_STEPS), int(SPEED_RANGE * SPEED_STEPS),
                                    controls.speed * SPEED_STEPS, self._guard(self._on_speed))
        layout.AddRow(_label("speed", 60), self.speed_slider, self.speed_label)

        # 도형 수동 방향, 관찰자 방향
        self.object_sliders = self._angle_rows(layout, "Object angles (deg)", controls.object_angles,
                                               controls.set_object_angle)
        self.observer_sliders = self._angle_rows(layout, "Observer angles (deg)", controls.observer_angles,
                                                 controls.set_observer_angle)

        # 조형물: 현재 프레임을 Rhino 메시로 / GLB, FBX 파일로 (VR에서 보기)
        layout.AddRow(_label("Sculpture (current frame)"))
        layout.AddRow(_button("Bake to Rhino", self._guard(self._on_bake)),
                      _button("Export GLB", self._guard(self._on_export_glb)),
                      _button("Export FBX", self._guard(self._on_export_fbx)))
        self.status_label = _label("")
        layout.AddRow(self.status_label)

        form = forms.Form()
        form.Title = "4D Viewer"
        form.Resizable = False
        form.Content = layout
        form.Closed += self._on_closed
        self.form = form
        self._update_labels()

    # 평면별 각도 슬라이더 여섯 줄. {plane: (slider, label)} 반환
    def _angle_rows(self, layout, title, angles, setter):
        layout.AddRow(_label(title))
        rows = {}
        for plane in PLANES:
            value_label = _label("", 60)
            slider = _slider(-ANGLE_RANGE, ANGLE_RANGE, angles[plane],
                             self._guard(self._make_angle_handler(plane, setter)))
            layout.AddRow(_label(plane, 60), slider, value_label)
            rows[plane] = (slider, value_label)
        return rows

    def _make_angle_handler(self, plane, setter):
        def handler(sender, e):
            setter(plane, sender.Value)
            self._changed()
        return handler

    # 이벤트 처리 중 오류가 Rhino UI로 퍼지지 않도록 감싼다
    def _guard(self, handler):
        def guarded(sender, e):
            try:
                handler(sender, e)
            except Exception as ex:
                if not self._error_reported:
                    self._error_reported = True
                    print("fourd panel error: {}".format(ex))
        return guarded

    def _play_text(self):
        return "Pause" if self.animator.running else "Play"

    def _update_labels(self):
        c = self.controls
        self.eye_label.Text = "{:.1f}".format(c.eye_distance)
        self.speed_label.Text = "{:.2f}".format(c.speed)
        self.section_label.Text = "{:+.2f}".format(c.section_fraction)
        for sliders, angles in ((self.object_sliders, c.object_angles), (self.observer_sliders, c.observer_angles)):
            for plane, (slider, label) in sliders.items():
                label.Text = "{:.0f}".format(angles[plane])

    # 설정이 바뀐 뒤: 라벨 갱신, 멈춰 있으면 한 번 다시 그린다 (재생 중이면 다음 프레임에 반영)
    def _changed(self):
        self._update_labels()
        if not self.animator.running:
            self.animator.render()

    # ---------------------------------------------------------------- 이벤트

    def _on_play(self, sender, e):
        if self.animator.running:
            self.animator.stop()
        else:
            self.animator.start()
        self.refresh()

    def _on_reset_object(self, sender, e):
        self.controls.reset_object(self.animator.t)
        self._set_sliders(self.object_sliders, self.controls.object_angles)
        self._changed()

    def _on_reset_observer(self, sender, e):
        self.controls.reset_observer()
        self._set_sliders(self.observer_sliders, self.controls.observer_angles)
        self._changed()

    def _set_sliders(self, sliders, angles):
        # 슬라이더 값을 코드에서 바꾸면 ValueChanged가 다시 불리지만 같은 값이라 결과는 같다
        for plane, (slider, _) in sliders.items():
            slider.Value = int(round(angles[plane]))

    def _on_shape(self, sender, e):
        self.controls.set_shape(self.controls.shape_names[sender.SelectedIndex])
        self._changed()

    def _on_display(self, sender, e):
        mode = DISPLAY_MODES[sender.SelectedIndex]
        self.controls.set_display(mode=mode)
        self.section_slider.Enabled = mode == "section"
        self._changed()

    def _on_section(self, sender, e):
        self.controls.set_display(fraction=sender.Value / float(SECTION_STEPS))
        self._changed()

    def _on_projection(self, sender, e):
        mode = PROJECTION_MODES[sender.SelectedIndex]
        self.controls.set_projection(mode=mode)
        self.eye_slider.Enabled = mode == "perspective"
        self._changed()

    def _on_eye(self, sender, e):
        self.controls.set_projection(eye_distance=sender.Value / float(EYE_STEPS))
        self._changed()

    def _on_motion_plane(self, sender, e):
        self.controls.set_motion(self.animator.t, plane=PLANES[sender.SelectedIndex])
        self._changed()

    def _on_speed(self, sender, e):
        self.controls.set_motion(self.animator.t, speed=sender.Value / float(SPEED_STEPS))
        self._changed()

    # 조형물 명령. 결과와 오류를 매번 패널과 명령창에 알린다 (다른 패널 오류처럼 한 번만이 아니다)
    def _sculpture(self, action, sender):
        c = self.controls
        try:
            message = action(baker, self.animator.scene, self.animator.t, c.config, c.shape)
        except Exception as ex:
            message = "failed: {}".format(ex)
        self.status_label.Text = message
        print("fourd: {}".format(message))

    def _on_bake(self, sender, e):
        def action(baker, scene, t, config, shape):
            layer, ids = baker.bake(scene, t, config, shape)
            return "baked {} meshes to layer {}".format(len(ids), layer)
        self._sculpture(action, sender)

    def _on_export_glb(self, sender, e):
        self._sculpture(lambda baker, *args: "saved " + baker.export_glb(*args), sender)

    def _on_export_fbx(self, sender, e):
        self._sculpture(lambda baker, *args: "saved " + baker.export_fbx(*args), sender)

    def _on_closed(self, sender, e):
        if sc.sticky.get(STICKY_KEY) is self:
            sc.sticky.pop(STICKY_KEY, None)

    # ---------------------------------------------------------------- 표시

    # 재생 상태가 바깥(main.py 등)에서 바뀐 뒤 버튼 글자를 맞춘다
    def refresh(self):
        self.play_button.Text = self._play_text()

    def show(self):
        try:
            self.form.Owner = Rhino.UI.RhinoEtoApp.MainWindow
        except Exception:
            pass   # 소유 창이 없어도 패널은 동작한다
        self.form.Show()

    def close(self):
        self.form.Close()


def current():
    return sc.sticky.get(STICKY_KEY)


def show_new(animator, controls):
    close_current()
    panel = ControlPanel(animator, controls)
    sc.sticky[STICKY_KEY] = panel
    panel.show()
    return panel


def close_current():
    panel = sc.sticky.pop(STICKY_KEY, None)
    if panel is not None:
        panel.close()
    return panel


def refresh_current():
    panel = current()
    if panel is not None:
        panel.refresh()
