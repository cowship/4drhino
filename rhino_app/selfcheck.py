# -*- coding: utf-8 -*-
"""
수학 엔진(fourd) 호환성 자체 점검.

Rhino 7 (IronPython 2.7)에서 실행:  _RunPythonScript <repo>/rhino_app/selfcheck.py
일반 Python에서도 실행 가능:       python rhino_app/selfcheck.py

pytest 없이 핵심 검증 항목을 직접 실행하고 결과를 출력한다.
"""
from __future__ import print_function

import math
import os
import sys
import traceback


def _setup_paths():
    # repo/src 와 repo 를 import 경로에 추가하고, 이전 실행에서 캐시된 모듈을 지운다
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


def _close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def _check_tesseract_structure():
    from fourd.polytope import Tesseract
    t = Tesseract()
    assert t.vertex_count() == 16, "vertex count {}".format(t.vertex_count())
    assert t.edge_count() == 32, "edge count {}".format(t.edge_count())
    assert len(set(tuple(v.data) for v in t.vertices)) == 16, "duplicate vertices"
    for a, b in t.edge_segments():
        assert _close(a.distance_to(b), 2.0), "edge length"
    for i in range(16):
        assert len(t.neighbors(i)) == 4, "vertex degree"


def _check_rotation():
    from fourd.geometry import Point4D, Vector4D
    from fourd.matrix import Matrix4D
    from fourd.rotation import Rotation4D
    rotations = [Rotation4D.coordinate_plane(p, 0.7, -0.4) for p in ("xy", "xz", "xw", "yz", "yw", "zw")]
    rotations.append(Rotation4D(Vector4D([1, 2, 3, 4]), Vector4D([-2, 1, 0.5, 3]), 1.1, 0.3))
    identity = Matrix4D.identity()
    p, q = Point4D([1, -2, 0.5, 3]), Point4D([-1, 4, 2, 0])
    for r in rotations:
        m = r.get_rotation_matrix()
        product = m.transpose() * m
        for i in range(4):
            for j in range(4):
                assert _close(product.data[i][j], identity.data[i][j]), "not orthogonal"
        assert _close(m.determinant(), 1.0), "determinant"
        assert _close(r.rotate_point(p).distance_to(r.rotate_point(q)), p.distance_to(q)), "distance"
    full = Rotation4D.coordinate_plane("xw", 2 * math.pi).get_rotation_matrix()
    for i in range(4):
        for j in range(4):
            assert _close(full.data[i][j], identity.data[i][j]), "2*pi rotation"


def _check_projection():
    from fourd.geometry import Point4D
    from fourd.polytope import Polytope
    from fourd.projection import OrthographicProjection, PerspectiveProjection
    assert OrthographicProjection().project_point(Point4D([1, 2, 3, 4])) == (1.0, 2.0, 3.0), "orthographic"
    p = PerspectiveProjection(4).project_point(Point4D([1, 1, 1, 2]))
    assert all(_close(c, 2.0) for c in p), "perspective {}".format(p)
    edge = Polytope([Point4D([0, 0, 0, 0]), Point4D([4, 0, 0, 4])], [(0, 1)])
    s = PerspectiveProjection(4, near=1).project(edge).segments[0]
    assert all(_close(a, b) for a, b in zip(s.end, (12.0, 0.0, 0.0))), "clipping {}".format(s.end)
    assert s.end_clipped and s.end_w == 3.0, "clipping flags"


def _check_scene():
    from fourd.polytope import Tesseract
    from fourd.projection import PerspectiveProjection
    from fourd.scene import RotationMotion, Scene
    scene = Scene(Tesseract(), RotationMotion.coordinate_plane("xw", 0.5), scale=10)
    frame = scene.frame(1.0)
    assert len(frame.lines) == 32 and len(frame.points) == 16, repr(frame)
    scene.projection = PerspectiveProjection(2.5, near=0.05)
    for step in range(50):
        bounds = scene.frame(step * 0.1).bounds()
        assert all(abs(c) < 1e6 for c in bounds[0] + bounds[1]), "perspective bounds"


def _check_camera():
    from fourd.camera import Camera4D
    from fourd.geometry import Point4D
    from fourd.polytope import Tesseract
    from fourd.rotation import Rotation4D
    from fourd.scene import RotationMotion, Scene
    camera = Camera4D.from_plane_angles({"xw": 0.4, "yz": -1.2}, Point4D([1, 2, -1, 0.5]))
    p = Point4D([0.3, -4, 2, 1])
    back = camera.to_world_point(camera.to_view_point(p))
    assert all(_close(a, b) for a, b in zip(back.data, p.data)), "view/world inverse"
    # 관찰자를 R만큼 돌린 장면 == 도형을 R^-1만큼 돌린 장면
    observer = Scene(Tesseract(), camera=Camera4D.from_plane_angles({"xw": 0.8}))
    turned = Scene(Tesseract(), object_orientation=Rotation4D.coordinate_plane("xw", -0.8).get_rotation_matrix())
    a = sorted(observer.frame().points)
    b = sorted(turned.frame().points)
    for (pa, ca), (pb, cb) in zip(a, b):
        assert all(_close(x, y) for x, y in zip(pa, pb)) and ca == cb, "observer vs object rotation"
    orbit = Scene(Tesseract(), camera_motion=RotationMotion.coordinate_plane("zw", 0.5))
    assert len(orbit.frame(2.0).lines) == 32, "camera motion frame"


def _check_shapes():
    from fourd.shapes import build_shape
    expected = {"5-cell": (5, 10, 10), "16-cell": (8, 24, 32), "24-cell": (24, 96, 96)}
    for name, (v, e, f) in sorted(expected.items()):
        shape = build_shape(name, 2.0)
        counts = (shape.vertex_count(), shape.edge_count(), shape.face_count())
        assert counts == (v, e, f), "{} counts {}".format(name, counts)
    big = build_shape("600-cell", 2.0)
    assert (big.vertex_count(), big.edge_count()) == (120, 720), "600-cell counts"
    assert len(build_shape("hypersphere", 2.0).edges) > 0, "hypersphere"


def _check_section():
    from fourd.polytope import Tesseract
    from fourd.scene import Scene
    from fourd.shapes import Hexadecachoron, Hypersphere
    cube = Scene(Tesseract(), section_offset=0.0).frame()
    assert (len(cube.points), len(cube.lines)) == (8, 12), "tesseract section {}".format(cube)
    octa = Scene(Hexadecachoron(1.0), section_offset=0.0).frame()
    assert (len(octa.points), len(octa.lines)) == (6, 12), "16-cell section {}".format(octa)
    sphere = Scene(Hypersphere(2.0), section_offset=1.0).frame()
    radius = (4 - 1) ** 0.5
    for a, b, _ in sphere.lines:
        assert _close(sum(c * c for c in a) ** 0.5, radius, 1e-6), "hypersphere section radius"


def _check_sculpture():
    # 조형물 메시와 GLB 바이트 (IronPython의 struct/bytearray/json 동작 확인)
    from fourd import gltf
    from fourd.mesh import fit_parts, frame_mesh
    from fourd.polytope import Tesseract
    from fourd.scene import Scene
    parts = frame_mesh(Scene(Tesseract(), scale=10.0).frame(0.5), 0.5, 1.2, 8)
    assert len(parts) >= 2, "mesh parts {}".format(parts)
    fitted, _ = fit_parts(parts, 1.0)
    data = gltf.glb_bytes(fitted)
    assert len(data) % 4 == 0, "glb alignment"
    document, binary = gltf.read_glb(data)
    assert document["buffers"][0]["byteLength"] == len(binary), "glb buffer length"
    assert len(document["meshes"][0]["primitives"]) == len(parts), "glb primitives"
    accessor = document["accessors"][document["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    assert accessor["min"][1] >= -1e-6 and accessor["max"][1] <= 1.0 + 1e-6, "glb size {}".format(accessor)
    cube = Scene(Tesseract(), section_offset=0.0).frame()
    solid = frame_mesh(cube, 0.05, 0.0, 6, solid_opacity=0.4)
    assert any(p.name.startswith("solid") and len(p.triangles) == 12 for p in solid), "section solid"


CHECKS = [
    ("tesseract: 16 vertices, 32 edges, equal edge lengths", _check_tesseract_structure),
    ("rotation: orthogonal, det +1, preserves distance, 2*pi restores", _check_rotation),
    ("projection: reference values and near-plane clipping", _check_projection),
    ("scene: prototype frame and perspective animation", _check_scene),
    ("camera: view/world inverse, observer rotation = inverse object rotation", _check_camera),
    ("shapes: 5/16/24/600-cell counts, hypersphere", _check_shapes),
    ("section: tesseract -> cube, 16-cell -> octahedron, hypersphere -> sphere", _check_section),
    ("sculpture: pipe/sphere mesh, section solid, GLB bytes", _check_sculpture),
]


def run():
    print("fourd self-check")
    print("Python {} ({})".format(sys.version.split()[0], sys.platform))
    try:
        _setup_paths()
        import fourd
        print("fourd {} loaded from {}".format(fourd.__version__, os.path.dirname(fourd.__file__)))
    except Exception:
        print("FAIL  could not import fourd")
        traceback.print_exc()
        return False

    failures = 0
    for name, check in CHECKS:
        try:
            check()
            print("PASS  " + name)
        except Exception:
            failures += 1
            print("FAIL  " + name)
            traceback.print_exc()
    if failures:
        print("{} of {} checks FAILED".format(failures, len(CHECKS)))
    else:
        print("All {} checks passed".format(len(CHECKS)))
    return failures == 0


if __name__ == "__main__":
    run()
