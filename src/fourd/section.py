# -*- coding: utf-8 -*-
"""
볼록 4차원 다포체의 2차원 면(2-face) 찾기와 초평면 단면(cross-section).

2차원 면 찾기
    꼭짓점 a와 그 이웃 b, c가 만드는 2차원 평면 L마다, L을 따라 모든 꼭짓점을 L의 직교 보공간
    (4차원에서는 2차원)으로 투영한다. L은 한 점 q로 투영된다.
    볼록 다포체 P에 대해 L ∩ P가 P의 면인 것은 q가 투영된 점들의 볼록 껍질의 꼭짓점인 것과 같다.
    2차원에서 q가 꼭짓점인지는 q에서 다른 점들로 향하는 방향들 사이의 가장 큰 각도 간격이
    π보다 큰지로 판정한다.

단면
    관찰자 좌표에서 초평면 w = c 로 자른다. 볼록 다포체의 단면은 3차원 볼록 다면체이고,
    그 모서리는 각 2차원 면과 초평면이 만나는 선분이다.
"""

import math

# 상대 허용 오차 (도형 크기에 곱해서 쓴다)
_TOLERANCE = 1e-9


def _sub(a, b):
    return [a[k] - b[k] for k in range(4)]


def _dot(a, b):
    return sum(a[k] * b[k] for k in range(4))


def _norm(a):
    return math.sqrt(_dot(a, a))


def _orthonormal_basis(u, v, tol):
    # u, v가 생성하는 평면의 정규직교 기저 (e1, e2)와 직교 보공간의 정규직교 기저 (f1, f2)
    nu = _norm(u)
    if nu <= tol:
        return None
    e1 = [x / nu for x in u]
    r = _sub(v, [_dot(v, e1) * x for x in e1])
    nr = _norm(r)
    if nr <= 1e-9 * max(nu, _norm(v)):
        return None   # u, v가 같은 직선 위
    e2 = [x / nr for x in r]
    basis = [e1, e2]
    for _ in range(2):
        best, best_norm = None, -1.0
        for i in range(4):
            c = [1.0 if k == i else 0.0 for k in range(4)]
            for b in basis:
                d = _dot(c, b)
                c = [c[k] - d * b[k] for k in range(4)]
            n = _norm(c)
            if n > best_norm:
                best, best_norm = c, n
        basis.append([x / best_norm for x in best])
    return basis


def _is_extreme(points2d, tol):
    # 원점이 points2d(원점이 아닌 점들)와 원점의 볼록 껍질에서 꼭짓점인지
    angles = sorted(math.atan2(y, x) for x, y in points2d if x * x + y * y > tol * tol)
    if not angles:
        return True
    gaps = [angles[i + 1] - angles[i] for i in range(len(angles) - 1)]
    gaps.append(angles[0] + 2 * math.pi - angles[-1])
    return max(gaps) > math.pi + 1e-9


def find_faces(vertices, edges):
    """
    볼록 다포체의 2차원 면 목록. 각 면은 경계를 따라 정렬된 꼭짓점 인덱스 튜플.

    vertices: 좌표 리스트 [[x, y, z, w], ...]
    edges:    (i, j) 리스트
    """
    n = len(vertices)
    if n < 3:
        return []
    center = [sum(v[k] for v in vertices) / float(n) for k in range(4)]
    scale = max([_norm(_sub(v, center)) for v in vertices] + [1e-300])
    tol = _TOLERANCE * scale * 1e3

    neighbors = [set() for _ in range(n)]
    for i, j in edges:
        neighbors[i].add(j)
        neighbors[j].add(i)

    faces = []
    checked = set()
    for a in range(n):
        around = sorted(neighbors[a])
        for x in range(len(around)):
            for y in range(x + 1, len(around)):
                b, c = around[x], around[y]
                key = frozenset((a, b, c))
                if key in checked:
                    continue
                pa = vertices[a]
                basis = _orthonormal_basis(_sub(vertices[b], pa), _sub(vertices[c], pa), tol)
                if basis is None:
                    checked.add(key)
                    continue
                e1, e2, f1, f2 = basis
                in_plane, outside = [], []
                for i in range(n):
                    d = _sub(vertices[i], pa)
                    p = (_dot(d, f1), _dot(d, f2))
                    if abs(p[0]) <= tol and abs(p[1]) <= tol:
                        in_plane.append(i)
                    else:
                        outside.append(p)
                # 같은 평면의 다른 꼭짓점 세 개 조합은 다시 검사하지 않는다
                for p in range(len(in_plane)):
                    for q in range(p + 1, len(in_plane)):
                        for r in range(q + 1, len(in_plane)):
                            checked.add(frozenset((in_plane[p], in_plane[q], in_plane[r])))
                if not _is_extreme(outside, tol):
                    continue
                # 평면 안에서 각도순으로 정렬
                coords = [(_dot(_sub(vertices[i], pa), e1), _dot(_sub(vertices[i], pa), e2)) for i in in_plane]
                cx = sum(p[0] for p in coords) / len(coords)
                cy = sum(p[1] for p in coords) / len(coords)
                order = sorted(range(len(in_plane)), key=lambda k: math.atan2(coords[k][1] - cy, coords[k][0] - cx))
                faces.append(tuple(in_plane[k] for k in order))
    return faces


def _key(p, tol):
    return tuple(int(round(c / tol)) for c in p)


def section_polytope(vertices, edges, faces, offset):
    """
    관찰자 좌표의 꼭짓점들을 초평면 w = offset 으로 자른 결과.

    vertices: 관찰자 좌표 [[x, y, z, w], ...]
    faces:    find_faces 결과 (비어 있으면 모서리와의 교점만 돌려준다)
    반환:     (segments, points)
              segments: [((x, y, z), (x, y, z)), ...]  단면 다면체의 모서리
              points:   [(x, y, z), ...]                단면 다면체의 꼭짓점 (모서리와 초평면의 교점)
    """
    if not vertices:
        return [], []
    center = [sum(v[k] for v in vertices) / float(len(vertices)) for k in range(4)]
    scale = max([_norm(_sub(v, center)) for v in vertices] + [1e-12])
    tol = 1e-9 * scale
    merge = 1e-7 * scale

    d = []
    for v in vertices:
        value = v[3] - offset
        d.append(0.0 if abs(value) <= tol else value)

    def crossing(i, j):
        t = d[i] / (d[i] - d[j])
        a, b = vertices[i], vertices[j]
        return tuple(a[k] + t * (b[k] - a[k]) for k in range(3))

    def on_plane(i):
        return tuple(vertices[i][k] for k in range(3))

    # 꼭짓점: 초평면 위의 꼭짓점 + 초평면을 가로지르는 모서리의 교점
    points = {}
    for i in range(len(vertices)):
        if d[i] == 0.0:
            p = on_plane(i)
            points.setdefault(_key(p, merge), p)
    for i, j in edges:
        if d[i] * d[j] < 0:
            p = crossing(i, j)
            points.setdefault(_key(p, merge), p)

    segments = {}

    def add_segment(p, q):
        kp, kq = _key(p, merge), _key(q, merge)
        if kp == kq:
            return
        segments.setdefault((min(kp, kq), max(kp, kq)), (p, q))

    for face in faces:
        m = len(face)
        if all(d[i] == 0.0 for i in face):
            for k in range(m):
                add_segment(on_plane(face[k]), on_plane(face[(k + 1) % m]))
            continue
        found = {}
        for k in range(m):
            i, j = face[k], face[(k + 1) % m]
            if d[i] == 0.0:
                p = on_plane(i)
                found.setdefault(_key(p, merge), p)
            elif d[i] * d[j] < 0:
                p = crossing(i, j)
                found.setdefault(_key(p, merge), p)
        found = list(found.values())
        if len(found) == 2:
            add_segment(found[0], found[1])
        elif len(found) > 2:
            # 수치 오차로 점이 더 생기면 가장 먼 두 점을 잇는다
            best = None
            for x in range(len(found)):
                for y in range(x + 1, len(found)):
                    dist = sum((found[x][k] - found[y][k]) ** 2 for k in range(3))
                    if best is None or dist > best[0]:
                        best = (dist, found[x], found[y])
            add_segment(best[1], best[2])
    return list(segments.values()), list(points.values())
