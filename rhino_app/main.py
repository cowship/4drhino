# -*- coding: utf-8 -*-
"""
4D 테서랙트를 Rhino 7 뷰포트에 표시한다.

실행:  _RunPythonScript <repo>/rhino_app/main.py

  - 처음 실행: 장면을 만들고 재생한다. 조작 패널(도형 회전, 관찰자 회전, 투영)이 열린다
  - 재생 중 다시 실행: 일시정지
  - 일시정지 상태에서 다시 실행: 아래 CONFIG를 다시 읽어 장면을 새로 만들고 이어서 재생
  - CONFIG의 animate가 False이면: 재생 중이었더라도 멈추고 start_time 시점의 정지 화면을 그린다
  - 지우기: _RunPythonScript <repo>/rhino_app/clear.py

설정은 아래 CONFIG에서 바꾼다. 바꿀 수 있는 항목과 기본값은 rhino_app/scene_config.py의
DEFAULT_CONFIG를 참고. 여기에 적은 항목만 기본값을 덮어쓴다.
"""
from __future__ import print_function

import os
import sys

CONFIG = {
    # 예시)
    # "projection": "perspective",
    # "rotation_plane": "xw",
    # "speed": 0.6,
    # "animate": False,
    # "observer_angles": {"zw": 45},    # 관찰자 방향 (도)
    # "observer_speed": 0.2,            # 관찰자가 observer_plane에서 저절로 돈다
    # "shape": "24-cell",               # 5-cell, 16-cell, 24-cell, 600-cell, duoprism, hypersphere, custom
    # "display": "section",             # 3차원 단면 보기
    # "custom_shape": "examples/shapes/cubic_pyramid.json",
}


def _setup_paths():
    # repo/src 와 repo 를 import 경로에 추가하고, 이전 실행에서 캐시된 모듈을 지운다
    # (Rhino는 한 번 import한 모듈을 기억하므로, 지우지 않으면 코드 수정이 반영되지 않는다)
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        raise RuntimeError("Run this file as a script (e.g. _RunPythonScript) so __file__ is defined.")
    root = os.path.dirname(here)
    for path in (root, os.path.join(root, "src")):
        if path not in sys.path:
            sys.path.insert(0, path)
    for name in list(sys.modules):
        if name.split(".")[0] in ("fourd", "rhino_app"):
            del sys.modules[name]


def main():
    _setup_paths()
    from rhino_app import controller, controls, panel, renderer, scene_config

    config = scene_config.merged_config(CONFIG)
    previous = controller.current()

    # 재생 모드에서 재생 중이면 일시정지
    # (정지 화면 모드이면 재생 중이었더라도 멈추고 정지 화면을 다시 그린다)
    if config["animate"] and previous is not None and previous.running:
        previous.stop()
        panel.refresh_current()
        print("fourd: paused at t = {:.2f} s (run again to resume, clear.py to remove)".format(previous.t))
        return

    # 재생 모드에서는 멈춘 시각부터 이어서, 정지 화면 모드에서는 설정한 시각으로
    if previous is not None and config["animate"]:
        start_time = previous.t
    else:
        start_time = config["start_time"]
    first_show = renderer.current() is None

    # 설정이 잘못되었으면 여기서 오류가 나고, 기존 화면은 그대로 남는다
    scene = scene_config.build_scene(config)
    frame = scene.frame(start_time)

    controller.stop_current()
    panel.close_current()
    conduit = renderer.show(frame, config["line_thickness"], config["point_radius"])

    if config["zoom_to_fit"] and first_show:
        renderer.zoom_to(renderer.to_bounding_box(scene_config.motion_bounds(scene, start_time)))

    animator = controller.Animator(scene, conduit, config["fps"], start_time)
    controller.register(animator)

    description = "{}, {} {}, {} plane".format(config["shape"], config["projection"], config["display"],
                                               config["rotation_plane"])
    if config["animate"]:
        animator.start()
    if config["show_panel"]:
        panel.show_new(animator, controls.ViewControls(scene, config))
    if config["animate"]:
        print("fourd: playing ({}). Run again to pause.".format(description))
    else:
        print("fourd: static frame at t = {} s ({}).".format(start_time, description))


if __name__ == "__main__":
    main()
