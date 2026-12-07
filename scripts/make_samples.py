# -*- coding: utf-8 -*-
"""
WebXR 뷰어(docs/)의 예제 GLB를 만든다. Rhino 없이 일반 Python으로 실행한다.

    .venv/bin/python scripts/make_samples.py
"""
from __future__ import print_function

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "src")]

from fourd import gltf  # noqa: E402
from rhino_app import scene_config, sculpture  # noqa: E402

SAMPLES = [
    ("tesseract", {"shape": "tesseract"}),
    ("600-cell", {"shape": "600-cell", "bake_tube_radius": 0.012, "bake_joint_radius": 0.03,
                  "bake_segments": 8}),
    ("24-cell-section", {"shape": "24-cell", "display": "section", "section_offset": 0.25}),
]
TIME = 0.5


def main():
    folder = os.path.join(ROOT, "docs", "samples")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    for name, overrides in SAMPLES:
        config = scene_config.merged_config(overrides)
        scene = scene_config.build_scene(config)
        parts = sculpture.export_parts(sculpture.build_parts(scene, TIME, config), config)
        path = os.path.join(folder, name + ".glb")
        size = gltf.write_glb(parts, path, name=name)
        print("{}: {} KB".format(os.path.relpath(path, ROOT), size // 1024))


if __name__ == "__main__":
    main()
