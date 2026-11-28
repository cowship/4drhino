import json
import math
from collections import Counter

import pytest

from fourd.camera import Camera4D
from fourd.geometry import Point4D
from fourd.polytope import Polytope, Tesseract, shortest_edges
from fourd.rotation import Rotation4D
from fourd.scene import Scene, SECTION_COLOR
from fourd.section import find_faces, section_polytope
from fourd.shapes import (SHAPES, Duoprism, Hexacosichoron, Hexadecachoron, Hypersphere, Icositetrachoron,
                          Pentachoron, build_shape, load_polytope, polytope_from_dict, sphere_wireframe)


def _edge_lengths(p):
    return [a.distance_to(b) for a, b in p.edge_segments()]


def _radii(p):
    c = p.centroid()
    return [v.distance_to(c) for v in p.vertices]


# 정다포체: (꼭짓점, 모서리, 2차원 면, 면의 꼭짓점 수, 한 꼭짓점의 이웃 수)
REGULAR = [
    (Tesseract, 16, 32, 24, 4, 4),
    (Pentachoron, 5, 10, 10, 3, 4),
    (Hexadecachoron, 8, 24, 32, 3, 6),
    (Icositetrachoron, 24, 96, 96, 3, 8),
    (Hexacosichoron, 120, 720, 1200, 3, 12),
]


@pytest.mark.parametrize("cls,vertices,edges,faces,face_size,degree", REGULAR)
def test_regular_polytope_structure(cls, vertices, edges, faces, face_size, degree):
    p = cls(2.0)
    assert p.vertex_count() == vertices
    assert p.edge_count() == edges
    assert p.face_count() == faces
    assert all(len(f) == face_size for f in p.faces())
    assert all(len(p.neighbors(i)) == degree for i in range(vertices))
    lengths = _edge_lengths(p)
    assert max(lengths) == pytest.approx(min(lengths))


@pytest.mark.parametrize("cls", [Pentachoron, Hexadecachoron, Icositetrachoron, Hexacosichoron])
def test_circumradius(cls):
    p = cls(3.0)
    assert all(r == pytest.approx(3.0) for r in _radii(p))
    assert p.centroid().data == pytest.approx([0, 0, 0, 0], abs=1e-12)


def test_known_edge_lengths():
    # 외접 반지름 1일 때 모서리 길이
    assert _edge_lengths(Pentachoron(1.0))[0] == pytest.approx(math.sqrt(5.0 / 2.0))
    assert _edge_lengths(Hexadecachoron(1.0))[0] == pytest.approx(math.sqrt(2.0))
    assert _edge_lengths(Icositetrachoron(1.0))[0] == pytest.approx(1.0)
    assert _edge_lengths(Hexacosichoron(1.0))[0] == pytest.approx(2 / (1 + 5 ** 0.5))


def test_faces_are_real_cycles():
    for p in (Tesseract(), Icositetrachoron(), Duoprism(3, 5)):
        edges = set(p.edges)
        for face in p.faces():
            for k in range(len(face)):
                i, j = face[k], face[(k + 1) % len(face)]
                assert (min(i, j), max(i, j)) in edges


def test_duoprism():
    d = Duoprism(3, 5, 2.0)
    assert d.vertex_count() == 15 and d.edge_count() == 30
    # 2차원 면: 정사각형 pq개 + 삼각형 q개 + 오각형 p개
    sizes = Counter(len(f) for f in d.faces())
    assert sizes == Counter({4: 15, 3: 5, 5: 3})
    assert all(r == pytest.approx(2.0) for r in _radii(d))
    with pytest.raises(ValueError):
        Duoprism(2, 4)
    with pytest.raises(TypeError):
        Duoprism(3.0, 4)


def test_hypersphere_wireframe_lies_on_sphere():
    h = Hypersphere(1.5, center=Point4D([1, 0, 0, 2]))
    assert all(r == pytest.approx(1.5) for r in [v.distance_to(h.center) for v in h.vertices])
    assert h.faces() == []
    assert h.centroid().data == [1, 0, 0, 2]
    assert not h.draw_vertices


def test_hypersphere_section_is_sphere():
    h = Hypersphere(2.0)
    center = Point4D([1, 2, 3, 0.5])
    segments, points = h.section(None, center, 0.5 + 1.2)
    r = math.sqrt(4 - 1.2 ** 2)
    assert segments and not points
    for a, b in segments:
        for p in (a, b):
            assert math.sqrt(sum((p[k] - center.data[k]) ** 2 for k in range(3))) == pytest.approx(r)
    assert h.section(None, center, 3.0) == ([], [])
    assert h.section(None, center, 2.5) == ([], [(1, 2, 3)])


def test_sphere_wireframe_counts():
    points, edges = sphere_wireframe((0, 0, 0), 1.0, meridians=2, parallels=1, segments=10)
    assert len(points) == len(edges) == 30


def test_shortest_edges():
    pts = [Point4D([0, 0, 0, 0]), Point4D([1, 0, 0, 0]), Point4D([0, 1, 0, 0]), Point4D([1, 1, 0, 0])]
    assert sorted(shortest_edges(pts)) == [(0, 1), (0, 2), (1, 3), (2, 3)]
    with pytest.raises(ValueError):
        shortest_edges([Point4D([0, 0, 0, 0]), Point4D([0, 0, 0, 0])])


def test_build_shape_names():
    for name in SHAPES:
        shape = build_shape(name, 2.0)
        assert isinstance(shape, Polytope)
    assert build_shape("duoprism", 2.0, (4, 6)).vertex_count() == 24
    with pytest.raises(ValueError):
        build_shape("dodecahedron")
    with pytest.raises(ValueError):
        build_shape("duoprism", 2.0, (3,))


# 사용자 정의 도형

CUBIC_PYRAMID = {
    "vertices": [[x, y, z, 0] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)] + [[0, 0, 0, 1.5]],
    "edges": [[i, j] for i in range(8) for j in range(i + 1, 8)
              if bin(i ^ j).count("1") == 1] + [[i, 8] for i in range(8)],
}


def test_custom_polytope_from_dict():
    p = polytope_from_dict(CUBIC_PYRAMID)
    assert p.vertex_count() == 9 and p.edge_count() == 20
    # 정육면체 면 6 + 옆면(삼각형) 12
    assert Counter(len(f) for f in p.faces()) == Counter({4: 6, 3: 12})


def test_custom_polytope_shortest_edges_and_nonconvex():
    p = polytope_from_dict({"vertices": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]})
    assert p.edge_count() == 6
    q = polytope_from_dict({"vertices": [[0, 0, 0, 0], [1, 0, 0, 0]], "edges": [[0, 1]], "convex": False})
    assert q.faces() == []


def test_custom_polytope_invalid():
    with pytest.raises(TypeError):
        polytope_from_dict([[0, 0, 0, 0]])
    with pytest.raises(ValueError):
        polytope_from_dict({"edges": []})
    with pytest.raises(ValueError):
        polytope_from_dict({"vertices": [[0, 0, 0]]})
    with pytest.raises(ValueError):
        polytope_from_dict({"vertices": [[0, 0, 0, 0]], "colour": 1})
    with pytest.raises(IndexError):
        polytope_from_dict({"vertices": [[0, 0, 0, 0]], "edges": [[0, 3]]})


def test_load_polytope(tmp_path):
    path = tmp_path / "shape.json"
    path.write_text(json.dumps(CUBIC_PYRAMID))
    assert load_polytope(str(path)).edge_count() == 20


def test_example_custom_shape_file():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = load_polytope(os.path.join(root, "examples", "shapes", "cubic_pyramid.json"))
    assert p.vertex_count() == 9 and p.edge_count() == 20 and p.face_count() == 18


# 단면 (section)

def _section(polytope, offset, camera=None):
    scene = Scene(polytope, camera=camera, section_offset=offset)
    frame = scene.frame()
    return frame


def _degrees_ok(frame):
    deg = Counter()
    keys = set(tuple(round(c, 6) for c in p) for p, _ in frame.points)
    for a, b, _ in frame.lines:
        for q in (a, b):
            deg[tuple(round(c, 6) for c in q)] += 1
    return all(d >= 3 for d in deg.values()) and set(deg) == keys


def _euler_faces(frame):
    # 볼록 다면체: V - E + F = 2
    return 2 - len(frame.points) + len(frame.lines)


def test_tesseract_middle_section_is_cube():
    frame = _section(Tesseract(), 0.0)
    assert len(frame.points) == 8 and len(frame.lines) == 12
    assert frame.bounds() == ((-1, -1, -1), (1, 1, 1))
    assert all(c == SECTION_COLOR for _, _, c in frame.lines)


def test_tesseract_section_in_boundary_cell_is_cube():
    # w = 1 은 테서랙트의 한 칸(cell) 그 자체
    frame = _section(Tesseract(), 1.0)
    assert len(frame.points) == 8 and len(frame.lines) == 12


def test_section_outside_is_empty():
    frame = _section(Tesseract(), 1.5)
    assert frame.lines == [] and frame.points == []


def test_16cell_middle_section_is_octahedron():
    frame = _section(Hexadecachoron(1.0), 0.0)
    assert len(frame.points) == 6 and len(frame.lines) == 12


def test_24cell_middle_section_is_cuboctahedron():
    # w = 0 인 꼭짓점: (+-1, +-1, 0)의 순열 12개 -> 육팔면체 (모서리 24)
    frame = _section(Icositetrachoron(2 ** 0.5), 0.0)
    assert len(frame.points) == 12 and len(frame.lines) == 24


def test_5cell_section_near_vertex_is_tetrahedron():
    p = Pentachoron(1.0)
    top = max(v.data[3] for v in p.vertices)
    frame = _section(p, top - 0.1)
    assert len(frame.points) == 4 and len(frame.lines) == 6


def test_tesseract_diagonal_section_through_center_is_octahedron():
    # 대각선 방향 (1,1,1,1)에 수직인 초평면으로 자르면 정팔면체
    from fourd.matrix import Matrix4D
    # 관찰자 w축을 (1,1,1,1)/2 로 맞추는 회전: 기저를 직접 만든다
    basis = [[0.5, -0.5, 0.5, -0.5], [0.5, 0.5, -0.5, -0.5], [0.5, -0.5, -0.5, 0.5], [0.5, 0.5, 0.5, 0.5]]
    orientation = Matrix4D([[basis[c][r] for c in range(4)] for r in range(4)])
    if orientation.determinant() < 0:
        basis[0] = [-x for x in basis[0]]
        orientation = Matrix4D([[basis[c][r] for c in range(4)] for r in range(4)])
    frame = _section(Tesseract(), 0.0, Camera4D(orientation=orientation))
    assert len(frame.points) == 6 and len(frame.lines) == 12


@pytest.mark.parametrize("name", ["tesseract", "5-cell", "16-cell", "24-cell", "600-cell", "duoprism"])
@pytest.mark.parametrize("offset", [0.0, 0.37, -0.9, 1.3])
def test_generic_sections_are_closed_polyhedra(name, offset):
    camera = Camera4D.from_plane_angles({"xw": 0.3, "yz": 0.5, "zw": 0.2})
    frame = _section(build_shape(name, 2.0), offset, camera)
    if frame.points:
        assert _degrees_ok(frame)
        assert _euler_faces(frame) >= 4


def test_section_follows_object_rotation():
    # 도형을 돌리면 단면이 바뀐다 (테서랙트를 xw로 45도 돌린 뒤 중심 단면: 직육면체 2 x 2 x 2*sqrt(2))
    scene = Scene(Tesseract(), object_orientation=Rotation4D.coordinate_plane("xw", math.pi / 4).get_rotation_matrix(),
                  section_offset=0.0)
    lower, upper = scene.frame().bounds()
    assert upper[0] - lower[0] == pytest.approx(2 * 2 ** 0.5)
    assert upper[1] - lower[1] == pytest.approx(2.0)


def test_nonconvex_section_shows_points_only():
    p = Polytope(Tesseract().vertices, Tesseract().edges, convex=False)
    frame = _section(p, 0.0)
    assert frame.lines == [] and len(frame.points) == 8


def test_section_frame_respects_show_vertices():
    scene = Scene(Tesseract(), section_offset=0.0, show_vertices=False)
    assert scene.frame().points == [] and len(scene.frame().lines) == 12


def test_scene_set_polytope_updates_pivot():
    scene = Scene(Tesseract())
    scene.set_polytope(Pentachoron(3.0))
    assert scene.radius == pytest.approx(3.0)
    assert scene.display == "projection"
    scene.set_section(0.2)
    assert scene.display == "section"
    with pytest.raises(TypeError):
        scene.set_polytope("5-cell")
    with pytest.raises(TypeError):
        scene.set_section("0.2")


def test_find_faces_small_inputs():
    assert find_faces([], []) == []
    assert section_polytope([], [], [], 0.0) == ([], [])
