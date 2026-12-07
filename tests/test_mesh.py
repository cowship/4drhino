import math

import pytest

from fourd.mesh import (FrameMesher, MeshPart, convex_hull, fit_parts, frame_mesh, parts_bounds, sphere,
                        tube)
from fourd.scene import Frame


def _sub(a, b):
    return tuple(a[k] - b[k] for k in range(3))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(a[k] * b[k] for k in range(3))


def signed_volume(vertices, triangles):
    # 닫힌 메시의 부피. 삼각형이 바깥을 향하면 양수
    return sum(_dot(vertices[i], _cross(vertices[j], vertices[k])) for i, j, k in triangles) / 6.0


def is_closed(triangles):
    # 모든 모서리가 반대 방향으로 정확히 한 번씩 쓰이면 닫혀 있고 방향이 일관된다
    edges = {}
    for i, j, k in triangles:
        for e in ((i, j), (j, k), (k, i)):
            edges[e] = edges.get(e, 0) + 1
    return all(count == 1 and edges.get((b, a)) == 1 for (a, b), count in edges.items())


def welded(vertices, triangles):
    # 같은 위치의 꼭짓점을 하나로 (뚜껑/면마다 따로 둔 꼭짓점을 합쳐 닫힘을 검사하기 위함)
    index, keys = {}, []
    for v in vertices:
        k = tuple(round(c, 9) for c in v)
        keys.append(index.setdefault(k, len(index)))
    return [(keys[i], keys[j], keys[k]) for i, j, k in triangles
            if len({keys[i], keys[j], keys[k]}) == 3]


def test_tube_is_closed_and_outward():
    v, n, t = tube((0, 0, 0), (1, 2, 3), 0.2, 16)
    assert len(v) == len(n)
    assert is_closed(welded(v, t))
    expected = math.pi * 0.2 ** 2 * math.sqrt(14)
    assert signed_volume(v, t) == pytest.approx(expected, rel=0.03)
    assert all(abs(_dot(x, x) - 1.0) < 1e-9 for x in n)


def test_tube_of_zero_length_is_empty():
    assert tube((1, 1, 1), (1, 1, 1), 0.1) == ([], [], [])


def test_sphere_is_closed_and_outward():
    center = (1.0, -2.0, 0.5)
    v, n, t = sphere(center, 0.5, 24)
    assert is_closed(welded(v, t))
    assert signed_volume([_sub(p, center) for p in v], t) == pytest.approx(4 / 3.0 * math.pi * 0.125, rel=0.03)
    for p, normal in zip(v, n):
        assert _sub(p, center) == pytest.approx(tuple(0.5 * c for c in normal))


def test_convex_hull_of_cube_with_inner_points():
    corners = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    points = corners + [(0.5, 0.5, 0.5), (0.2, 0.3, 0.4)]
    hull = convex_hull(points)
    assert len(hull) == 12                      # 정사각형 면 6개 x 삼각형 2개
    assert is_closed(hull)
    assert signed_volume(points, hull) == pytest.approx(1.0)
    used = set(i for f in hull for i in f)
    assert used == set(range(8))


def test_convex_hull_of_flat_points_is_empty():
    assert convex_hull([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]) == []
    assert convex_hull([(0, 0, 0), (1, 1, 1), (2, 2, 2)]) == []


def _square_frame(color_a=(200, 0, 0), color_b=(0, 0, 200)):
    a, b, c, d = (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)
    lines = [(a, b, color_a), (b, c, color_a), (c, d, color_b), (d, a, color_b)]
    points = [(p, color_a) for p in (a, b, c, d)]
    return Frame(lines, points)


def test_frame_mesh_groups_by_color():
    parts = frame_mesh(_square_frame(), 0.05, 0.1, segments=8)
    names = sorted(p.name.split("_")[0] for p in parts)
    assert names == ["edges", "edges", "joints"]
    colors = sorted(p.color for p in parts if p.name.startswith("edges"))
    assert colors == [(0, 0, 200), (200, 0, 0)]
    joints = [p for p in parts if p.name.startswith("joints")][0]
    assert len(joints.vertices) == 4 * len(sphere((0, 0, 0), 1, 8)[0])


def test_color_steps_merge_close_colors_and_average_them():
    frame = _square_frame((190, 0, 0), (194, 0, 0))
    parts = frame_mesh(frame, 0.05, 0.0, segments=8, color_steps=12)
    edges = [p for p in parts if p.name.startswith("edges")]
    assert len(edges) == 1
    assert 190 < edges[0].color[0] < 194 and edges[0].color[1:] == (0, 0)
    exact = frame_mesh(frame, 0.05, 0.0, segments=8, color_steps=0)
    assert len(exact) == 2


def test_frame_without_points_gets_elbow_spheres():
    frame = _square_frame()
    frame.points = []
    parts = frame_mesh(frame, 0.05, 0.1, segments=8)
    assert not any(p.name.startswith("joints") for p in parts)
    tube_vertices = len(tube((0, 0, 0), (1, 0, 0), 0.05, 8)[0])
    elbow_vertices = len(sphere((0, 0, 0), 0.05, 8)[0])
    assert sum(len(p.vertices) for p in parts) == 4 * tube_vertices + 4 * elbow_vertices


def test_solid_from_section_lines():
    corners = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    lines = [(a, b, (30, 150, 90)) for a in corners for b in corners
             if a < b and sum(abs(a[k] - b[k]) for k in range(3)) == 1]
    parts = frame_mesh(Frame(lines, []), 0.02, 0.0, segments=6, solid_opacity=0.4)
    solids = [p for p in parts if p.name.startswith("solid")]
    assert len(solids) == 1 and solids[0].opacity == 0.4
    assert len(solids[0].triangles) == 12
    assert signed_volume(solids[0].vertices, solids[0].triangles) == pytest.approx(1.0)


def test_mesher_rejects_bad_sizes():
    with pytest.raises(ValueError):
        FrameMesher(0.0)
    with pytest.raises(ValueError):
        FrameMesher(0.1, segments=2)


def test_fit_parts_scales_and_puts_on_floor():
    part = MeshPart("p", (1, 2, 3))
    part.add([(10, 20, 5), (30, 20, 5), (10, 60, 15)], [(0, 0, 1)] * 3, [(0, 1, 2)])
    fitted, factor = fit_parts([part], 2.0)
    assert factor == pytest.approx(2.0 / 40)
    lower, upper = parts_bounds(fitted)
    assert lower == pytest.approx((-0.5, -1.0, 0.0))
    assert upper == pytest.approx((0.5, 1.0, 0.5))
    centered, _ = fit_parts([part], 2.0, on_floor=False)
    assert parts_bounds(centered)[0][2] == pytest.approx(-0.25)
    # 원본은 그대로
    assert part.vertices[0] == (10, 20, 5)


def test_fit_parts_of_nothing():
    assert fit_parts([], 1.0) == ([], 1.0)
