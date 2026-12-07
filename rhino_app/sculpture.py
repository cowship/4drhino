# -*- coding: utf-8 -*-
"""
조형물 만들기: 장면의 한 프레임 -> 색깔별 메시(fourd.mesh.MeshPart), 내보내기 파일 이름.
Rhino에 의존하지 않는다 (Rhino 문서에 넣는 일은 baker.py).
"""

import os
import time

from fourd.mesh import fit_parts, frame_mesh
from rhino_app import scene_config

EXPORT_FORMATS = ("glb", "fbx")


def _number(config, key, minimum=None, maximum=None):
    value = config[key]
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError("{} must be a number.".format(key))
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise ValueError("{} must be between {} and {}.".format(key, minimum, maximum))
    return float(value)


def build_parts(scene, t, config):
    """
    시각 t의 프레임을 메시로. 좌표는 Rhino 화면과 같다 (배율 포함).
    파이프/구 반지름은 도형 외접 반지름(화면 배율 적용)에 대한 비율로 정한다.
    """
    tube = _number(config, "bake_tube_radius", 1e-6, 1.0)
    joint = _number(config, "bake_joint_radius", 0.0, 1.0)
    segments = int(_number(config, "bake_segments", 3, 64))
    steps = int(_number(config, "bake_color_steps", 0, 255))
    opacity = _number(config, "bake_solid_opacity", 0.0, 1.0)

    size = scene.radius * scene.scale
    if size <= 0:
        raise ValueError("The shape has no size.")
    solid = None
    if config["bake_solid"] and scene.display == "section" and scene.polytope.convex:
        solid = opacity
    parts = frame_mesh(scene.frame(t), tube * size, joint * size, segments, steps, solid)
    if not parts:
        raise ValueError("Nothing to bake: the frame is empty (is the section outside the shape?).")
    return parts


def export_parts(parts, config):
    # 내보내기용: 가장 긴 변 export_size 미터, 가운데를 원점에 (바닥은 높이 0)
    size = _number(config, "export_size", 1e-6)
    fitted, _ = fit_parts(parts, size, bool(config["export_on_floor"]))
    return fitted


def export_folder(config):
    folder = config["export_folder"]
    return folder if os.path.isabs(folder) else os.path.join(scene_config.REPO_ROOT, folder)


def base_name(shape, display, now=None):
    # 예: tesseract_projection_20261207-153012
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return "{}_{}_{}".format(shape, display, stamp).replace(" ", "_")


def export_path(config, shape, display, fmt, now=None):
    if fmt not in EXPORT_FORMATS:
        raise ValueError("format must be one of {}, not {!r}".format(", ".join(EXPORT_FORMATS), fmt))
    folder = export_folder(config)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    name = base_name(shape, display, now)
    return os.path.join(folder, "{}.{}".format(name, fmt))
