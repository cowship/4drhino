# -*- coding: utf-8 -*-
"""
WebXR 뷰어의 실시간 4D 모드(docs/fourd.js)가 쓰는 도형 데이터 docs/shapes.json 을 만든다.
Rhino 없이 일반 Python으로 실행한다.

    .venv/bin/python scripts/make_live_shapes.py

꼭짓점, 모서리, 2차원 면(볼록 도형의 단면용)을 fourd에서 계산해 그대로 저장한다.
회전, 투영, 단면은 브라우저가 매 프레임 계산한다. 크기는 외접 반지름 1.
"""
from __future__ import print_function

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "src")]

from fourd.shapes import Hypersphere, build_shape, load_polytope  # noqa: E402

# (id, 화면 이름, 도형 만들기, 단면/꼭짓점 크기 배율)
SHAPES = [
    ("tesseract", "테서랙트 (8-cell)", lambda: build_shape("tesseract", 1.0), 1.0),
    ("5-cell", "5-cell", lambda: build_shape("5-cell", 1.0), 1.0),
    ("16-cell", "16-cell", lambda: build_shape("16-cell", 1.0), 1.0),
    ("24-cell", "24-cell", lambda: build_shape("24-cell", 1.0), 1.0),
    ("600-cell", "600-cell", lambda: build_shape("600-cell", 1.0), 0.5),
    ("duoprism-3-4", "3-4 듀오프리즘", lambda: build_shape("duoprism", 1.0, (3, 4)), 1.0),
    ("duoprism-6-6", "6-6 듀오프리즘", lambda: build_shape("duoprism", 1.0, (6, 6)), 0.7),
    ("hypersphere", "초구 (3-sphere)", lambda: build_shape("hypersphere", 1.0), 0.6),
    ("cubic-pyramid", "정육면체 뿔",
     lambda: load_polytope(os.path.join(ROOT, "examples", "shapes", "cubic_pyramid.json")), 1.0),
]

DIGITS = 9


def _round(values):
    return [round(float(v), DIGITS) + 0.0 for v in values]


def shape_data(shape_id, label, polytope, thickness):
    pivot = polytope.centroid()
    radius = max(v.distance_to(pivot) for v in polytope.vertices)
    data = {
        "id": shape_id,
        "name": label,
        "vertices": [_round(v.data) for v in polytope.vertices],
        "edges": [list(e) for e in polytope.edges],
        "faces": [list(f) for f in polytope.faces()],
        "convex": polytope.convex,
        "drawVertices": polytope.draw_vertices,
        "pivot": _round(pivot.data),
        "radius": round(radius, DIGITS),
        "thickness": thickness,
    }
    if isinstance(polytope, Hypersphere):
        # 단면은 wireframe이 아니라 식으로 구한다 (fourd.shapes.Hypersphere.section)
        data["hypersphere"] = {
            "radius": polytope.radius,
            "center": _round(polytope.center.data),
            "meridians": polytope.meridians,
            "parallels": polytope.parallels,
            "segments": polytope.segments,
        }
    return data


def build_all():
    return {"version": 1, "shapes": [shape_data(i, n, make(), k) for i, n, make, k in SHAPES]}


def main():
    path = os.path.join(ROOT, "docs", "shapes.json")
    with open(path, "w") as f:
        json.dump(build_all(), f, separators=(",", ":"))
        f.write("\n")
    print("{}: {} KB".format(os.path.relpath(path, ROOT), os.path.getsize(path) // 1024))


if __name__ == "__main__":
    main()
