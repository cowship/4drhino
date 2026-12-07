# -*- coding: utf-8 -*-
"""
main.py 설정값(dict) -> fourd Scene 생성. Rhino에 의존하지 않는다.
"""

import math
import os

from fourd.camera import Camera4D
from fourd.shapes import SHAPES, build_shape, load_polytope, polytope_from_dict
from fourd.projection import OrthographicProjection, PerspectiveProjection
from fourd.rotation import PLANES, plane_rotation_matrix
from fourd.scene import RotationMotion, Scene

DEFAULT_CONFIG = {
    # 도형
    "shape": "tesseract",            # tesseract, 5-cell, 16-cell, 24-cell, 600-cell, duoprism,
                                     # hypersphere, custom
    "size": 2.0,                     # 외접 반지름 (테서랙트는 한 변의 길이이며 외접 반지름과 같다)
    "duoprism_sides": [3, 4],        # duoprism: p각형 x q각형
    "custom_shape": None,            # custom: dict 또는 JSON 파일 경로 (상대 경로는 저장소 기준)
                                     # 예: "examples/shapes/cubic_pyramid.json"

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
    "display": "projection",         # "projection" (4D -> 3D 투영) 또는 "section" (3차원 단면)
    "section_offset": 0.0,           # 단면 위치: 도형 중심에서 관찰자 w 방향 거리 / 외접 반지름 (-1 ~ 1)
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

    # 조형물 (bake: 현재 프레임 -> Rhino 메시, GLB/FBX 내보내기)
    "bake_tube_radius": 0.025,       # 모서리 파이프 반지름 / 도형 외접 반지름
    "bake_joint_radius": 0.06,       # 꼭짓점 구 반지름 / 도형 외접 반지름 (0: 구 없음)
    "bake_segments": 12,             # 파이프/구 둘레 분할 수 (클수록 매끈하고 파일이 커진다)
    "bake_color_steps": 12,          # 깊이 색을 채널마다 몇 단계로 묶을지 (재질 수, 0: 묶지 않음)
    "bake_solid": True,              # 단면 모드: 단면 다면체를 반투명 솔리드로도 만든다
    "bake_solid_opacity": 0.35,      # 단면 솔리드 불투명도 (0~1)
    "export_size": 1.0,              # 내보낼 때 가장 긴 변의 길이 (미터)
    "export_on_floor": True,         # 내보낼 때 바닥을 높이 0에 둔다 (VR/AR에서 바닥 위에 놓임)
    "export_folder": "exports",      # GLB/FBX 저장 폴더 (상대 경로는 저장소 기준)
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


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISPLAY_MODES = ("projection", "section")


def build_polytope(config, name=None):
    name = config["shape"] if name is None else name
    if name == "custom":
        custom = config["custom_shape"]
        if custom is None:
            raise ValueError("shape 'custom' needs custom_shape (a dict or a JSON file path).")
        if isinstance(custom, dict):
            return polytope_from_dict(custom)
        path = custom if os.path.isabs(custom) else os.path.join(REPO_ROOT, custom)
        return load_polytope(path)
    return build_shape(name, config["size"], tuple(config["duoprism_sides"]))


# 패널에서 고를 수 있는 도형 이름 (custom_shape가 있으면 custom 포함)
def shape_names(config):
    names = list(SHAPES)
    if config["custom_shape"] is not None:
        names.append("custom")
    return names


# 단면 위치(외접 반지름에 대한 비율) -> Scene.section_offset. 투영 모드이면 None
def section_offset(config_display, fraction, radius):
    if config_display not in DISPLAY_MODES:
        raise ValueError("display must be 'projection' or 'section', not {!r}".format(config_display))
    if config_display == "projection":
        return None
    if not isinstance(fraction, (int, float)) or isinstance(fraction, bool):
        raise TypeError("section_offset must be a number.")
    return float(fraction) * radius


def build_scene(config):
    motion = RotationMotion.coordinate_plane(config["rotation_plane"], config["speed"], config["speed2"])
    polytope = build_polytope(config)
    camera = Camera4D(polytope.centroid(), plane_rotation_matrix(angles_to_radians(config["observer_angles"])))
    if config["observer_plane"] not in PLANES:
        raise ValueError("observer_plane must be one of {}".format(", ".join(PLANES)))
    camera_motion = None
    if config["observer_speed"]:
        camera_motion = RotationMotion.coordinate_plane(config["observer_plane"], config["observer_speed"])
    scene = Scene(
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
    scene.set_section(section_offset(config["display"], config["section_offset"], scene.radius))
    return scene
