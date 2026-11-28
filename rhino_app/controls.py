# -*- coding: utf-8 -*-
"""
조작 패널의 상태와 동작. Rhino/Eto에 의존하지 않는다 (panel.py가 위젯을 여기에 연결한다).

ViewControls는 Scene을 직접 바꾼다. Animator가 같은 Scene을 그리므로, 재생 중이면 다음
프레임에 반영되고, 멈춰 있으면 panel이 한 번 다시 그린다.

  - 도형 방향:   평면별 각도(도) 슬라이더. 시간과 무관한 수동 회전
  - 도형 회전:   회전 평면과 각속도. 재생 중에 바꿔도 도형이 튀지 않도록
                 그때까지 돈 만큼을 '누적 방향'에 넣고 그 시각부터 새로 돈다
  - 관찰자 방향: 평면별 각도(도) 슬라이더 (관찰자 축 기준, 도형 중심 주위)
  - 투영:        직교 / 원근, 원근 투영의 눈 거리
  - 도형:        종류 바꾸기 (관찰자는 새 도형의 중심을 바라본다)
  - 표시:        투영 / 단면, 단면 위치 (외접 반지름에 대한 비율)
"""

import math

from fourd.matrix import Matrix4D
from fourd.projection import OrthographicProjection, PerspectiveProjection
from fourd.rotation import PLANES, plane_rotation_matrix
from fourd.scene import RotationMotion
from rhino_app import scene_config

PROJECTION_MODES = ("orthographic", "perspective")


def _check_plane(plane):
    if plane not in PLANES:
        raise ValueError("Plane must be one of {}, not {!r}".format(", ".join(PLANES), plane))


def _check_number(name, value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError("{} must be a number.".format(name))
    return float(value)


def _radians(angles_deg):
    return dict((p, math.radians(a)) for p, a in angles_deg.items())


class ViewControls(object):

    def __init__(self, scene, config):
        self.scene = scene
        self.config = dict(config)
        self.shape = config["shape"]
        self.shape_names = scene_config.shape_names(config)
        self.display = config["display"]
        self.section_fraction = float(config["section_offset"])
        self.object_angles = dict((p, 0.0) for p in PLANES)
        self.object_angles.update(dict((p, float(a)) for p, a in config["object_angles"].items()))
        self.observer_angles = dict((p, 0.0) for p in PLANES)
        self.observer_angles.update(dict((p, float(a)) for p, a in config["observer_angles"].items()))
        self.projection_mode = config["projection"]
        self.eye_distance = float(config["eye_distance"])
        self.near = float(config["near"])
        self.motion_plane = config["rotation_plane"]
        self.speed = float(config["speed"])
        self.speed2 = float(config["speed2"])
        # 재생 중 회전 운동을 바꿀 때까지 돈 방향 (수동 방향 다음, 현재 운동 이전에 적용)
        self._accumulated = Matrix4D.identity()
        self._apply_object()

    # ---------------------------------------------------------------- 도형

    def _apply_object(self):
        manual = plane_rotation_matrix(_radians(self.object_angles))
        self.scene.set_object_orientation(self._accumulated * manual)

    def set_object_angle(self, plane, degrees):
        _check_plane(plane)
        self.object_angles[plane] = _check_number("degrees", degrees)
        self._apply_object()

    # 시각 t에서 회전 운동을 바꾼다 (plane, speed, speed2 중 주어진 것만)
    def set_motion(self, t, plane=None, speed=None, speed2=None):
        t = _check_number("t", t)
        if plane is not None:
            _check_plane(plane)
        new_plane = self.motion_plane if plane is None else plane
        new_speed = self.speed if speed is None else _check_number("speed", speed)
        new_speed2 = self.speed2 if speed2 is None else _check_number("speed2", speed2)

        motion = self.scene.motion
        if motion is not None:
            self._accumulated = motion.at(t).get_rotation_matrix() * self._accumulated
        self.motion_plane, self.speed, self.speed2 = new_plane, new_speed, new_speed2
        self.scene.set_motion(RotationMotion.coordinate_plane(new_plane, new_speed, new_speed2, start_time=t))
        self._apply_object()

    # 도형을 처음 방향으로 (수동 각도 0, 누적 회전 제거, 시각 t부터 다시 회전)
    def reset_object(self, t):
        t = _check_number("t", t)
        self.object_angles = dict((p, 0.0) for p in PLANES)
        self._accumulated = Matrix4D.identity()
        self.scene.set_motion(RotationMotion.coordinate_plane(self.motion_plane, self.speed, self.speed2,
                                                              start_time=t))
        self._apply_object()

    # ---------------------------------------------------------------- 관찰자

    def set_observer_angle(self, plane, degrees):
        _check_plane(plane)
        self.observer_angles[plane] = _check_number("degrees", degrees)
        self.scene.set_observer_angles(_radians(self.observer_angles))

    def reset_observer(self):
        self.observer_angles = dict((p, 0.0) for p in PLANES)
        self.scene.set_observer_angles({})

    # ---------------------------------------------------------------- 투영

    def set_projection(self, mode=None, eye_distance=None):
        mode = self.projection_mode if mode is None else mode
        if mode not in PROJECTION_MODES:
            raise ValueError("projection must be one of {}, not {!r}".format(", ".join(PROJECTION_MODES), mode))
        eye = self.eye_distance if eye_distance is None else _check_number("eye_distance", eye_distance)
        if mode == "perspective":
            projection = PerspectiveProjection(eye, self.near)   # 값 검증
        else:
            projection = OrthographicProjection()
        self.projection_mode, self.eye_distance = mode, eye
        self.scene.set_projection(projection)

    # ---------------------------------------------------------------- 도형, 표시

    def set_shape(self, name):
        if name not in self.shape_names:
            raise ValueError("shape must be one of {}, not {!r}".format(", ".join(self.shape_names), name))
        polytope = scene_config.build_polytope(self.config, name)
        self.scene.set_polytope(polytope)
        self.scene.set_camera(self.scene.camera.with_target(self.scene.pivot))
        self.shape = name
        self._apply_section()

    def set_display(self, mode=None, fraction=None):
        mode = self.display if mode is None else mode
        fraction = self.section_fraction if fraction is None else _check_number("fraction", fraction)
        scene_config.section_offset(mode, fraction, 1.0)   # 값 검증
        self.display, self.section_fraction = mode, fraction
        self._apply_section()

    def _apply_section(self):
        self.scene.set_section(scene_config.section_offset(self.display, self.section_fraction, self.scene.radius))
