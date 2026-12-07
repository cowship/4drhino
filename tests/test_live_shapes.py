# -*- coding: utf-8 -*-
"""
docs/shapes.json (WebXR 뷰어의 실시간 4D 모드 도형 데이터) 검사.

fourd.js와 Python의 프레임 비교는 브라우저가 필요하므로 scripts/check_live_js.py로 따로 한다.
"""
import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_script():
    path = os.path.join(ROOT, "scripts", "make_live_shapes.py")
    spec = importlib.util.spec_from_file_location("make_live_shapes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _saved():
    with open(os.path.join(ROOT, "docs", "shapes.json")) as f:
        return json.load(f)


def test_shapes_json_is_up_to_date():
    # 도형 코드를 바꿨다면: .venv/bin/python scripts/make_live_shapes.py
    expected = json.loads(json.dumps(_load_script().build_all()))
    assert _saved() == expected


def test_shapes_json_is_consistent():
    data = _saved()
    ids = [s["id"] for s in data["shapes"]]
    assert len(ids) == len(set(ids))
    assert "tesseract" in ids
    for shape in data["shapes"]:
        n = len(shape["vertices"])
        assert all(len(v) == 4 for v in shape["vertices"])
        assert all(0 <= i < n and 0 <= j < n and i != j for i, j in shape["edges"])
        assert all(len(f) >= 3 and all(0 <= i < n for i in f) for f in shape["faces"])
        assert shape["radius"] > 0 and shape["thickness"] > 0
        if shape["convex"] and "hypersphere" not in shape:
            assert shape["faces"], shape["id"]


def test_face_counts():
    faces = dict((s["id"], len(s["faces"])) for s in _saved()["shapes"])
    assert faces["tesseract"] == 24
    assert faces["5-cell"] == 10
    assert faces["16-cell"] == 32
    assert faces["24-cell"] == 96
    assert faces["600-cell"] == 1200
    assert faces["duoprism-3-4"] == 3 + 4 + 12
