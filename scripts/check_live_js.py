# -*- coding: utf-8 -*-
"""
docs/fourd.js(브라우저용 4D 계산)가 Python fourd와 같은 프레임을 만드는지 확인한다.

헤드리스 Chromium(Playwright)에서 fourd.js를 실행해 여러 설정의 프레임을 계산하고,
같은 설정으로 Python Scene.frame()을 계산해 선분, 점, 색을 비교한다.

    pip install playwright && python -m playwright install chromium
    python scripts/check_live_js.py            (Playwright가 있는 Python으로 실행)
"""
from __future__ import print_function

import functools
import json
import os
import sys
import threading
from http.server import HTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "src")]

from rhino_app import scene_config  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

TOLERANCE = 1e-6

SHAPE_CONFIG = {
    "tesseract": {"shape": "tesseract"},
    "5-cell": {"shape": "5-cell"},
    "16-cell": {"shape": "16-cell"},
    "24-cell": {"shape": "24-cell"},
    "600-cell": {"shape": "600-cell"},
    "duoprism-3-4": {"shape": "duoprism", "duoprism_sides": [3, 4]},
    "duoprism-6-6": {"shape": "duoprism", "duoprism_sides": [6, 6]},
    "hypersphere": {"shape": "hypersphere"},
    "cubic-pyramid": {"shape": "custom", "custom_shape": "examples/shapes/cubic_pyramid.json"},
}

# (평면, 속도, 속도2, 시각, 도형 각도(도), 관찰자 각도(도), 투영, 눈 거리, 표시, 단면 비율)
CASES = [
    ("xw", 0.6, 0.0, 0.5, {}, {}, "orthographic", 2.5, "projection", 0.0),
    ("yz", 0.8, 0.3, 1.7, {"xw": 30, "zw": -20}, {"yw": 25}, "orthographic", 2.5, "projection", 0.0),
    ("zw", -0.5, 0.9, 2.3, {"xy": 10}, {}, "perspective", 2.5, "projection", 0.0),
    ("xw", 0.7, 0.0, 1.1, {"yw": 40}, {"xz": 15}, "perspective", 1.3, "projection", 0.0),
    ("xw", 0.6, 0.0, 0.5, {}, {}, "orthographic", 2.5, "section", 0.0),
    ("yw", 0.6, 0.4, 1.3, {"xz": 20}, {"zw": 35}, "orthographic", 2.5, "section", 0.3),
    ("xy", 0.6, 0.0, 0.9, {"xw": 45}, {}, "orthographic", 2.5, "section", -0.55),
]


def python_frame(shape_id, case):
    plane, speed, speed2, t, obj, obs, projection, eye, display, fraction = case
    overrides = dict(SHAPE_CONFIG[shape_id])
    overrides.update({
        "size": 1.0, "scale": 1.0, "rotation_plane": plane, "speed": speed, "speed2": speed2,
        "object_angles": obj, "observer_angles": obs, "projection": projection,
        "eye_distance": eye * 1.0, "near": 0.05, "display": display, "section_offset": fraction,
    })
    scene = scene_config.build_scene(scene_config.merged_config(overrides))
    frame = scene.frame(t)
    return {"lines": [[list(a), list(b), list(c)] for a, b, c in frame.lines],
            "points": [[list(p), list(c)] for p, c in frame.points]}


JS = """
async ([cases]) => {
  const f = await import('./fourd.js');
  const data = await (await fetch('./shapes.json')).json();
  const shapes = Object.fromEntries(data.shapes.map(s => [s.id, s]));
  const rad = d => d * Math.PI / 180;
  const toRad = o => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, rad(v)]));
  return cases.map(([id, [plane, speed, speed2, t, obj, obs, projection, eye, display, fraction]]) => {
    const shape = shapes[id];
    const frame = f.computeFrame(shape, {
      orientation: f.multiply(f.planeRotation(plane, speed * t, speed2 * t), f.planeAngles(toRad(obj))),
      observer: f.planeAngles(toRad(obs)),
      projection, eyeDistance: eye, near: 0.05, display, section: fraction * shape.radius,
    });
    const color = w => w === null ? f.SECTION_COLOR : f.depthColor(w, shape.radius);
    return {
      lines: frame.lines.map(l => [l.a, l.b, color(l.w)]),
      points: frame.points.map(p => [p.p, color(p.w)]),
    };
  });
}
"""


def _canonical_line(line):
    a, b, color = line
    return tuple(a), tuple(b), tuple(color)


def _close(p, q):
    return all(abs(x - y) <= TOLERANCE for x, y in zip(p, q))


def _match(expected, actual, close):
    # 순서와 무관하게 하나씩 짝짓는다
    remaining = list(actual)
    for item in expected:
        for k, other in enumerate(remaining):
            if close(item, other):
                del remaining[k]
                break
        else:
            return "missing {}".format(item)
    if remaining:
        return "extra {}".format(remaining[0])
    return None


def compare(expected, actual):
    lines_e = [_canonical_line(l) for l in expected["lines"]]
    lines_a = [_canonical_line(l) for l in actual["lines"]]
    err = _match(lines_e, lines_a,
                 lambda x, y: ((_close(x[0], y[0]) and _close(x[1], y[1])) or (_close(x[0], y[1]) and _close(x[1], y[0])))
                 and max(abs(c - d) for c, d in zip(x[2], y[2])) <= 1)
    if err:
        return "lines: " + err
    err = _match([(tuple(p), tuple(c)) for p, c in expected["points"]],
                 [(tuple(p), tuple(c)) for p, c in actual["points"]],
                 lambda x, y: _close(x[0], y[0]) and max(abs(c - d) for c, d in zip(x[1], y[1])) <= 1)
    if err:
        return "points: " + err
    return None


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    handler = functools.partial(QuietHandler, directory=os.path.join(ROOT, "docs"))
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:{}/".format(server.server_address[1])

    jobs = [(shape_id, case) for shape_id in SHAPE_CONFIG for case in CASES]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url + "shapes.json")
        results = page.evaluate(JS, [[[s, list(c)] for s, c in jobs]])
        browser.close()
    server.shutdown()

    failures = 0
    for (shape_id, case), actual in zip(jobs, results):
        expected = python_frame(shape_id, case)
        err = compare(expected, actual)
        label = "{} {} {} {}".format(shape_id, case[0], case[6], case[8])
        if err:
            failures += 1
            print("FAIL", label, "-", err)
        else:
            print("ok  ", label, "({} lines, {} points)".format(len(expected["lines"]), len(expected["points"])))
    print("{} / {} cases match".format(len(jobs) - failures, len(jobs)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
