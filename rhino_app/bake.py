# -*- coding: utf-8 -*-
"""
지금 보이는 4D 장면의 한 프레임을 조형물로 만든다.

실행:  _RunPythonScript <repo>/rhino_app/bake.py

  - main.py가 실행 중이면 그 장면의 현재 시각(재생 중이면 그 순간)과 패널 설정을 쓴다
  - 아니면 main.py의 CONFIG로 장면을 만들어 start_time 시점을 쓴다
  - 아래 BAKE에서 무엇을 할지 고른다. GLB/FBX는 export_folder(기본: <repo>/exports)에 저장된다

조형물의 굵기, 색, 크기 설정(bake_*, export_*)은 main.py의 CONFIG에 적는다.
기본값은 rhino_app/scene_config.py의 DEFAULT_CONFIG 참고.
"""
from __future__ import print_function

import os
import sys

BAKE = {
    "rhino": True,     # Rhino 문서에 메시로 넣기 ("4D Bake" 레이어)
    "glb": True,       # GLB 파일 (VR: Quest 브라우저, WebXR 뷰어, Blender, Unity glTFast)
    "fbx": True,       # FBX 파일 (Unity, Unreal)
}


def _setup_paths():
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        raise RuntimeError("Run this file as a script (e.g. _RunPythonScript) so __file__ is defined.")
    root = os.path.dirname(here)
    for path in (root, os.path.join(root, "src")):
        if path not in sys.path:
            sys.path.insert(0, path)


def current_scene():
    # (scene, t, config, shape): 실행 중인 장면, 없으면 main.py CONFIG로 새로 만든 장면
    from rhino_app import controller, panel, scene_config
    animator = controller.current()
    if animator is not None:
        view = panel.current()
        if view is not None:
            return animator.scene, animator.t, view.controls.config, view.controls.shape
        config = scene_config.merged_config(_main_config())
        return animator.scene, animator.t, config, config["shape"]
    config = scene_config.merged_config(_main_config())
    return scene_config.build_scene(config), config["start_time"], config, config["shape"]


def _main_config():
    from rhino_app import main as main_script
    return main_script.CONFIG


def main():
    _setup_paths()
    from rhino_app import baker

    scene, t, config, shape = current_scene()
    print("fourd: sculpture of {} ({}) at t = {:.2f} s".format(shape, scene.display, t))
    if BAKE["rhino"]:
        layer, ids = baker.bake(scene, t, config, shape)
        print("fourd: baked {} meshes to layer {}".format(len(ids), layer))
    if BAKE["glb"]:
        print("fourd: saved {}".format(baker.export_glb(scene, t, config, shape)))
    if BAKE["fbx"]:
        print("fourd: saved {}".format(baker.export_fbx(scene, t, config, shape)))


if __name__ == "__main__":
    main()
