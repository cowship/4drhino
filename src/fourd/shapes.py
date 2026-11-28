# -*- coding: utf-8 -*-
"""
여러 가지 4차원 도형.

  - Pentachoron (5-cell):        정사면체 5개로 둘러싸인 4차원 단체. 꼭짓점 5, 모서리 10, 면 10
  - Hexadecachoron (16-cell):    정축체(cross-polytope). 꼭짓점 8, 모서리 24, 면 32
  - Icositetrachoron (24-cell):  꼭짓점 24, 모서리 96, 면 96
  - Hexacosichoron (600-cell):   꼭짓점 120, 모서리 720, 면 1200
  - Duoprism(p, q):              p각형과 q각형의 곱. 꼭짓점 pq, 모서리 2pq
  - Hypersphere:                 3차원 구면(3-sphere)의 wireframe. 단면은 해석적으로 구한다
  - 사용자 정의 도형:            polytope_from_dict / load_polytope (JSON)

크기는 모두 외접 반지름(중심에서 꼭짓점까지의 거리)으로 정한다.
(Tesseract(size)는 한 변이 size이고, 외접 반지름도 size이다.)
"""

import json
import math

from .geometry import Point4D
from .polytope import Polytope, Tesseract, shortest_edges

PHI = (1 + 5 ** 0.5) / 2.0


def _check_radius(radius):
    if not isinstance(radius, (int, float)) or isinstance(radius, bool):
        raise TypeError("Radius must be a number.")
    if radius <= 0:
        raise ValueError("Radius must be positive.")
    return float(radius)


def _scaled_points(coords, radius):
    # 좌표들을 외접 반지름이 radius가 되도록 늘인 Point4D 목록
    current = max(math.sqrt(sum(c * c for c in p)) for p in coords)
    k = radius / current
    return [Point4D([c * k for c in p]) for p in coords]


def _all_pairs(n):
    return [(i, j) for i in range(n) for j in range(i + 1, n)]


class Pentachoron(Polytope):
    """5-cell (4-단체). 모든 꼭짓점 쌍이 모서리로 이어진다."""

    def __init__(self, radius=2.0):
        radius = _check_radius(radius)
        s = 1 / 5 ** 0.5
        coords = [[1, 1, 1, -s], [1, -1, -1, -s], [-1, 1, -1, -s], [-1, -1, 1, -s], [0, 0, 0, 4 * s]]
        Polytope.__init__(self, _scaled_points(coords, radius), _all_pairs(5))
        self.radius = radius


class Hexadecachoron(Polytope):
    """16-cell. 꼭짓점은 각 좌표축 위의 +-radius, 서로 반대편이 아닌 꼭짓점끼리 모두 이어진다."""

    def __init__(self, radius=2.0):
        radius = _check_radius(radius)
        coords = []
        for axis in range(4):
            for sign in (1, -1):
                p = [0, 0, 0, 0]
                p[axis] = sign
                coords.append(p)
        edges = [(i, j) for i, j in _all_pairs(8) if i // 2 != j // 2]
        Polytope.__init__(self, _scaled_points(coords, radius), edges)
        self.radius = radius


class Icositetrachoron(Polytope):
    """24-cell. 꼭짓점은 (+-1, +-1, 0, 0)의 모든 순열."""

    def __init__(self, radius=2.0):
        radius = _check_radius(radius)
        coords = []
        for i in range(4):
            for j in range(i + 1, 4):
                for si in (1, -1):
                    for sj in (1, -1):
                        p = [0, 0, 0, 0]
                        p[i], p[j] = si, sj
                        coords.append(p)
        vertices = _scaled_points(coords, radius)
        Polytope.__init__(self, vertices, shortest_edges(vertices))
        self.radius = radius


def _even_permutations():
    result = []
    for a in range(4):
        for b in range(4):
            for c in range(4):
                for d in range(4):
                    perm = (a, b, c, d)
                    if len(set(perm)) < 4:
                        continue
                    inversions = sum(1 for x in range(4) for y in range(x + 1, 4) if perm[x] > perm[y])
                    if inversions % 2 == 0:
                        result.append(perm)
    return result


class Hexacosichoron(Polytope):
    """
    600-cell. 꼭짓점 120개 (외접 반지름 1 기준):
      (+-1/2, +-1/2, +-1/2, +-1/2)                     16개
      (+-1, 0, 0, 0)의 순열                              8개
      (+-phi, +-1, +-1/phi, 0)/2 의 짝순열              96개
    """

    def __init__(self, radius=2.0):
        radius = _check_radius(radius)
        coords = []
        for i in range(16):
            coords.append([0.5 if (i >> k) & 1 else -0.5 for k in range(4)])
        for axis in range(4):
            for sign in (1, -1):
                p = [0, 0, 0, 0]
                p[axis] = sign
                coords.append(p)
        base = [PHI / 2, 0.5, 1 / (2 * PHI), 0.0]
        for perm in _even_permutations():
            for signs in range(8):
                values = [base[0] * (-1 if signs & 1 else 1),
                          base[1] * (-1 if signs & 2 else 1),
                          base[2] * (-1 if signs & 4 else 1),
                          0.0]
                p = [0.0] * 4
                for k in range(4):
                    p[perm[k]] = values[k]
                coords.append(p)
        vertices = _scaled_points(coords, radius)
        Polytope.__init__(self, vertices, shortest_edges(vertices))
        self.radius = radius


class Duoprism(Polytope):
    """
    p-q 듀오프리즘: xy 평면의 정p각형과 zw 평면의 정q각형의 곱.
    꼭짓점 (i, j) = (r cos 2πi/p, r sin 2πi/p, r cos 2πj/q, r sin 2πj/q), r = radius/sqrt(2)
    """

    def __init__(self, p=3, q=4, radius=2.0):
        for name, value in (("p", p), ("q", q)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError("{} must be an integer.".format(name))
            if value < 3:
                raise ValueError("{} must be at least 3.".format(name))
        radius = _check_radius(radius)
        r = radius / 2 ** 0.5
        vertices = []
        for i in range(p):
            for j in range(q):
                a, b = 2 * math.pi * i / p, 2 * math.pi * j / q
                vertices.append(Point4D([r * math.cos(a), r * math.sin(a), r * math.cos(b), r * math.sin(b)]))
        edges = []
        for i in range(p):
            for j in range(q):
                here = i * q + j
                edges.append((here, ((i + 1) % p) * q + j))
                edges.append((here, i * q + (j + 1) % q))
        Polytope.__init__(self, vertices, edges)
        self.p, self.q, self.radius = p, q, radius


def _circle(center, u, v, r, segments, vertices, edges):
    # center에서 (u, v) 평면 위 반지름 r인 원을 segments개의 선분으로 추가
    start = len(vertices)
    for k in range(segments):
        a = 2 * math.pi * k / segments
        c, s = math.cos(a), math.sin(a)
        vertices.append([center[i] + r * (c * u[i] + s * v[i]) for i in range(len(center))])
    for k in range(segments):
        edges.append((start + k, start + (k + 1) % segments))


def sphere_wireframe(center, radius, meridians=4, parallels=3, segments=24):
    """
    3차원 구면의 wireframe: 경선(meridian) 원과 위선(parallel) 원.
    center: (x, y, z). 반환: (꼭짓점 [(x, y, z)...], 모서리 [(i, j)...])
    """
    vertices, edges = [], []
    z = (0.0, 0.0, 1.0)
    for m in range(meridians):
        a = math.pi * m / meridians
        _circle(center, (math.cos(a), math.sin(a), 0.0), z, radius, segments, vertices, edges)
    for p in range(1, parallels + 1):
        theta = math.pi * p / (parallels + 1)
        c = (center[0], center[1], center[2] + radius * math.cos(theta))
        _circle(c, (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), radius * math.sin(theta), segments, vertices, edges)
    return [tuple(v) for v in vertices], edges


class Hypersphere(Polytope):
    """
    3차원 구면 S^3 (4차원 공의 경계)의 wireframe.

    w = R cos(πk/(levels+1)) 높이마다 그 높이의 단면인 2차원 구면(반지름 R sin(...))을
    경선과 위선 원으로 그린다. 회전하면 이 구면들이 섞이며 4차원 구조가 드러난다.

    단면은 wireframe이 아니라 정확한 식으로 구한다:
    중심의 관찰자 좌표가 c이면 초평면 w = h 의 단면은 중심 (c_x, c_y, c_z),
    반지름 sqrt(R^2 - (h - c_w)^2) 인 2차원 구면이다.
    """

    draw_vertices = False

    def __init__(self, radius=2.0, center=None, levels=5, meridians=4, parallels=3, segments=24):
        radius = _check_radius(radius)
        if center is None:
            center = Point4D([0.0, 0.0, 0.0, 0.0])
        if not isinstance(center, Point4D):
            raise TypeError("Center must be an instance of Point4D.")
        for name, value, low in (("levels", levels, 1), ("meridians", meridians, 1),
                                 ("parallels", parallels, 0), ("segments", segments, 3)):
            if not isinstance(value, int) or isinstance(value, bool) or value < low:
                raise ValueError("{} must be an integer >= {}.".format(name, low))
        vertices, edges = [], []
        for k in range(1, levels + 1):
            angle = math.pi * k / (levels + 1)
            w = center.data[3] + radius * math.cos(angle)
            points, circle_edges = sphere_wireframe(center.data[:3], radius * math.sin(angle),
                                                    meridians, parallels, segments)
            start = len(vertices)
            vertices.extend(Point4D([p[0], p[1], p[2], w]) for p in points)
            edges.extend((start + i, start + j) for i, j in circle_edges)
        Polytope.__init__(self, vertices, edges, convex=False)
        self.radius = radius
        self.center = Point4D(list(center.data))
        self.meridians, self.parallels, self.segments = meridians, parallels, segments

    def centroid(self):
        return Point4D(list(self.center.data))

    def section(self, view, center_view, offset):
        h = offset - center_view.data[3]
        if abs(h) > self.radius:
            return [], []
        r = math.sqrt(max(0.0, self.radius ** 2 - h ** 2))
        c = tuple(center_view.data[:3])
        if r <= 1e-9 * self.radius:
            return [], [c]
        points, edges = sphere_wireframe(c, r, self.meridians, self.parallels, self.segments)
        return [(points[i], points[j]) for i, j in edges], []


# ------------------------------------------------------------------ 사용자 정의 도형

def polytope_from_dict(data):
    """
    {"vertices": [[x, y, z, w], ...],
     "edges":    [[i, j], ...],     # 생략하면 가장 짧은 거리의 꼭짓점 쌍을 잇는다
     "convex":   true}              # 생략하면 true. 볼록이 아니면 false (단면은 교점만 표시)
    """
    if not isinstance(data, dict):
        raise TypeError("Custom shape must be a dict with 'vertices' (and optional 'edges', 'convex').")
    unknown = set(data) - set(["vertices", "edges", "convex", "name"])
    if unknown:
        raise ValueError("Unknown custom shape keys: {}".format(", ".join(sorted(unknown))))
    if "vertices" not in data:
        raise ValueError("Custom shape needs 'vertices'.")
    raw = data["vertices"]
    if not isinstance(raw, list) or not raw:
        raise ValueError("'vertices' must be a non-empty list.")
    vertices = []
    for v in raw:
        if not isinstance(v, (list, tuple)) or len(v) != 4:
            raise ValueError("Each vertex must have 4 coordinates: {!r}".format(v))
        vertices.append(Point4D([float(c) if isinstance(c, (int, float)) and not isinstance(c, bool) else c
                                 for c in v]))
    edges = data.get("edges")
    if edges is None:
        edges = shortest_edges(vertices)
    else:
        edges = [tuple(e) if isinstance(e, list) else e for e in edges]
    return Polytope(vertices, edges, convex=data.get("convex", True))


def load_polytope(path):
    """JSON 파일에서 사용자 정의 도형을 읽는다. 형식은 polytope_from_dict 참고."""
    with open(path) as f:
        return polytope_from_dict(json.load(f))


# ------------------------------------------------------------------ 이름으로 만들기

SHAPES = ("tesseract", "5-cell", "16-cell", "24-cell", "600-cell", "duoprism", "hypersphere")


def build_shape(name, size=2.0, duoprism_sides=(3, 4)):
    """
    이름으로 도형을 만든다. size는 외접 반지름 (테서랙트는 한 변의 길이 = 외접 반지름).
    """
    if name == "tesseract":
        return Tesseract(size=size)
    if name == "5-cell":
        return Pentachoron(size)
    if name == "16-cell":
        return Hexadecachoron(size)
    if name == "24-cell":
        return Icositetrachoron(size)
    if name == "600-cell":
        return Hexacosichoron(size)
    if name == "duoprism":
        if not isinstance(duoprism_sides, (list, tuple)) or len(duoprism_sides) != 2:
            raise ValueError("duoprism_sides must be two integers, e.g. (3, 4).")
        return Duoprism(duoprism_sides[0], duoprism_sides[1], size)
    if name == "hypersphere":
        return Hypersphere(size)
    raise ValueError("Unknown shape {!r}. Choose one of: {}".format(name, ", ".join(SHAPES)))
