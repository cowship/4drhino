# -*- coding: utf-8 -*-
"""
main.py 설정값(dict) -> fourd Scene 생성. Rhino에 의존하지 않는다.
"""

import math

from fourd.camera import Camera4D
from fourd.polytope import Tesseract
from fourd.projection import OrthographicProjection, PerspectiveProjection
from fourd.rotation import PLANES, plane_rotation_matrix
from fourd.scene import RotationMotion, Scene

DEFAULT_CONFIG = {
    # 도형
    "size": 2.0,                     # 테서랙트 한 변의 길이

    # 도형 회전 (각속도 단위: rad/s)
    "rotation_plane": "xw",          # xy, xz, xw, yz, yw, zw
    "speed": 0.6,                    # 회전 평면에서의 각속도
    "speed2": 0.0,                   # 직교 평면에서의 각속도 (0이면 단순 회전)
    "object_angles": {},             # 도형의 처음 방향, 평면별 각도(도). 예: {"xw": 30}

    # 관찰자 (도형 중심을 바라보며 그 주위를 돈다)
    "observer_angles": {},           # 관찰자 방향, 평면별 각도(도). 예: {"zw": 45}
    "observer_plane": "zw",          # 관찰자가 저절로 도는 평면 (관찰자 축 기준)
    "observer_speed": 0.0,           # 관찰자 각속도 (rad/s, 0이면 돌지 않음)

    # 투영
    "projection": "orthographic",    # "orthographic" 또는 "perspective"
    "eye_distance": 4.0,             # 원근 투영: 눈의 위치 w = d
    "near": 0.1,                     # 원근 투영: 근접 평면 거리

    # 표시
    "scale": 10.0,                   # Rhino 단위 배율
    "depth_coloring": True,          # w 깊이에 따른 색상
    "show_vertices": True,
    "line_thickness": 2,             # 픽셀
    "point_radius": 4,               # 픽셀

    # 재생
    "animate": True,                 # False이면 start_time 시점의 정지 화면
    "start_time": 0.5,               # 처음 그릴 시각(초)
    "fps": 30,
    "zoom_to_fit": True,             # 처음 그릴 때 화면을 도형에 맞춤
    "show_panel": True,              # 조작 패널(회전, 관찰자, 투영) 창을 연다
}


def merged_config(overrides=None):
    config = dict(DEFAULT_CONFIG)
    if overrides:
        unknown = set(overrides) - set(DEFAULT_CONFIG)
        if unknown:
            raise KeyError("Unknown config keys: {}".format(", ".join(sorted(unknown))))
        config.update(overrides)
    return config


def build_projection(config):
    mode = config["projection"]
    if mode == "orthographic":
        return OrthographicProjection()
    if mode == "perspective":
        return PerspectiveProjection(config["eye_distance"], config["near"])
    raise ValueError("projection must be 'orthographic' or 'perspective', not {!r}".format(mode))


# 평면별 각도(도) dict -> 라디안 dict. 잘못된 평면 이름은 오류
def angles_to_radians(angles_deg):
    if not isinstance(angles_deg, dict):
        raise TypeError("Angles must be a dict like {'xw': 30}.")
    unknown = [p for p in angles_deg if p not in PLANES]
    if unknown:
        raise ValueError("Unknown rotation planes: {}".format(", ".join(sorted(unknown))))
    result = {}
    for plane, value in angles_deg.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise TypeError("Angle for plane {} must be a number.".format(plane))
        result[plane] = math.radians(value)
    return result


def motion_bounds(scene, start_time=0.0, samples=48):
    # 회전하는 동안 도형이 차지하는 대략적인 범위 (화면 맞춤용)
    # 여러 시각의 프레임 범위를 합친다. 회전하지 않으면 한 프레임의 범위
    speeds = [0.0]
    for motion in (scene.motion, scene.camera_motion):
        if motion is not None:
            speeds.extend([abs(motion.speed1), abs(motion.speed2)])
    positive = [s for s in speeds if s > 0]
    if not positive:
        times = [start_time]
    else:
        # 가장 느린 회전이 한 바퀴 도는 동안 (빠른 회전은 그 사이 여러 바퀴)
        period = 2 * math.pi / min(positive)
        count = samples * max(1, int(math.ceil(max(positive) / min(positive))))
        count = min(count, samples * 8)
        times = [start_time + period * k / float(count) for k in range(count)]
    lower, upper = None, None
    for t in times:
        bounds = scene.frame(t).bounds()
        if bounds is None:
            continue
        if lower is None:
            lower, upper = bounds
        else:
            lower = tuple(min(a, b) for a, b in zip(lower, bounds[0]))
            upper = tuple(max(a, b) for a, b in zip(upper, bounds[1]))
    return None if lower is None else (lower, upper)


def build_scene(config):
    motion = RotationMotion.coordinate_plane(config["rotation_plane"], config["speed"], config["speed2"])
    polytope = Tesseract(size=config["size"])
    camera = Camera4D(polytope.centroid(), plane_rotation_matrix(angles_to_radians(config["observer_angles"])))
    if config["observer_plane"] not in PLANES:
        raise ValueError("observer_plane must be one of {}".format(", ".join(PLANES)))
    camera_motion = None
    if config["observer_speed"]:
        camera_motion = RotationMotion.coordinate_plane(config["observer_plane"], config["observer_speed"])
    return Scene(
        polytope,
        motion=motion,
        projection=build_projection(config),
        scale=config["scale"],
        depth_coloring=config["depth_coloring"],
        show_vertices=config["show_vertices"],
        camera=camera,
        camera_motion=camera_motion,
        object_orientation=plane_rotation_matrix(angles_to_radians(config["object_angles"])),
    )
