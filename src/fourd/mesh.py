# -*- coding: utf-8 -*-
"""
Frame(3D 선분과 점) -> 실제 형상(삼각형 메시). 조형물 bake와 GLB/FBX 내보내기에 쓴다.

Rhino에 의존하지 않는다 (IronPython 2.7과 Python 3에서 모두 동작).

  - 모서리: 원기둥 파이프 (양 끝 막음)
  - 꼭짓점: 구 (joint). 꼭짓점이 없는 끝(곡선 와이어프레임의 꺾이는 곳)에는 파이프 굵기의 작은 구
  - 단면 모드: 단면 다면체를 닫힌 볼록 솔리드로 (선택)

결과는 색깔별 MeshPart 목록이다. 같은 색의 모서리/구는 한 메시로 합쳐지고, 하나의 재질이 된다.
좌표는 Rhino와 같은 Z-up이다 (glTF로 쓸 때 gltf.py가 Y-up으로 바꾼다).
"""

import math


class MeshPart(object):
    """
    한 색(재질)의 삼각형 메시.

    vertices:  [(x, y, z), ...]
    normals:   [(x, y, z), ...]  꼭짓점마다 하나 (단위 벡터)
    triangles: [(i, j, k), ...]  반시계 방향이 바깥쪽
    color:     (r, g, b) 0~255 (sRGB)
    opacity:   0~1 (1: 불투명)
    """

    def __init__(self, name, color, opacity=1.0):
        self.name = name
        self.color = tuple(int(c) for c in color)
        self.opacity = float(opacity)
        self.vertices = []
        self.normals = []
        self.triangles = []

    def __repr__(self):
        return "MeshPart({!r}, {} vertices, {} triangles)".format(self.name, len(self.vertices),
                                                                  len(self.triangles))

    def add(self, vertices, normals, triangles):
        base = len(self.vertices)
        self.vertices.extend(vertices)
        self.normals.extend(normals)
        self.triangles.extend((a + base, b + base, c + base) for a, b, c in triangles)

    def bounds(self):
        if not self.vertices:
            return None
        lower = tuple(min(v[k] for v in self.vertices) for k in range(3))
        upper = tuple(max(v[k] for v in self.vertices) for k in range(3))
        return lower, upper

    # 좌표를 p -> p * factor + offset 으로 옮긴 새 MeshPart
    def transformed(self, factor, offset):
        part = MeshPart(self.name, self.color, self.opacity)
        part.vertices = [tuple(v[k] * factor + offset[k] for k in range(3)) for v in self.vertices]
        part.normals = list(self.normals)
        part.triangles = list(self.triangles)
        return part


# ---------------------------------------------------------------- 벡터

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _length(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    n = _length(a)
    return (a[0] / n, a[1] / n, a[2] / n)


# a에 수직인 단위 벡터 두 개 (a는 단위 벡터)
def _perpendicular_basis(a):
    helper = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = _unit(_cross(a, helper))
    return u, _cross(a, u)


# ---------------------------------------------------------------- 기본 형상

def tube(start, end, radius, segments=12):
    """
    start-end 를 잇는 원기둥 (양 끝 원판으로 막음). 길이가 0이면 빈 결과.
    반환: (vertices, normals, triangles)
    """
    axis = _sub(end, start)
    length = _length(axis)
    if length <= 0.0 or radius <= 0.0:
        return [], [], []
    a = _mul(axis, 1.0 / length)
    u, v = _perpendicular_basis(a)
    ring = []
    for k in range(segments):
        angle = 2.0 * math.pi * k / segments
        ring.append(_add(_mul(u, math.cos(angle)), _mul(v, math.sin(angle))))

    vertices, normals, triangles = [], [], []
    # 옆면: 두 고리
    for center in (start, end):
        for d in ring:
            vertices.append(_add(center, _mul(d, radius)))
            normals.append(d)
    for k in range(segments):
        k2 = (k + 1) % segments
        triangles.append((k, k2, segments + k2))
        triangles.append((k, segments + k2, segments + k))
    # 뚜껑: 끝마다 중심점 + 고리 (법선은 축 방향, 가장자리가 날카롭게 보이도록 꼭짓점을 따로 둔다)
    for center, n, flip in ((start, _mul(a, -1.0), True), (end, a, False)):
        base = len(vertices)
        vertices.append(center)
        normals.append(n)
        for d in ring:
            vertices.append(_add(center, _mul(d, radius)))
            normals.append(n)
        for k in range(segments):
            i, j = base + 1 + k, base + 1 + (k + 1) % segments
            triangles.append((base, j, i) if flip else (base, i, j))
    return vertices, normals, triangles


def sphere(center, radius, segments=12, rings=None):
    """
    UV 구. rings: 위도 방향 분할 수 (기본: segments의 절반).
    반환: (vertices, normals, triangles)
    """
    if radius <= 0.0:
        return [], [], []
    rings = max(2, segments // 2) if rings is None else rings
    vertices, normals, triangles = [], [], []
    for i in range(rings + 1):
        theta = math.pi * i / rings
        st, ct = math.sin(theta), math.cos(theta)
        for k in range(segments):
            phi = 2.0 * math.pi * k / segments
            n = (st * math.cos(phi), st * math.sin(phi), ct)
            vertices.append(_add(center, _mul(n, radius)))
            normals.append(n)
    for i in range(rings):
        for k in range(segments):
            k2 = (k + 1) % segments
            a, b = i * segments + k, i * segments + k2
            c, d = (i + 1) * segments + k2, (i + 1) * segments + k
            if i != 0:
                triangles.append((a, d, b))       # 극점에서는 넓이 0인 삼각형을 만들지 않는다
            if i != rings - 1:
                triangles.append((b, d, c))
    return vertices, normals, triangles


# ---------------------------------------------------------------- 볼록 껍질

def convex_hull(points, tol=None):
    """
    3차원 점들의 볼록 껍질 삼각형 [(i, j, k), ...] (바깥에서 보아 반시계).
    점들이 한 평면 위에 있는 등 부피가 없으면 [].
    """
    n = len(points)
    if n < 4:
        return []
    center = _mul(_sum(points), 1.0 / n)
    scale = max(_length(_sub(p, center)) for p in points)
    if scale <= 0.0:
        return []
    tol = 1e-9 * scale if tol is None else tol

    # 처음 사면체: 가장 먼 두 점, 그 직선에서 가장 먼 점, 그 평면에서 가장 먼 점
    i0 = 0
    i1 = max(range(n), key=lambda i: _length(_sub(points[i], points[i0])))
    i0 = max(range(n), key=lambda i: _length(_sub(points[i], points[i1])))
    d01 = _sub(points[i1], points[i0])
    if _length(d01) <= tol:
        return []
    i2 = max(range(n), key=lambda i: _length(_cross(d01, _sub(points[i], points[i0]))))
    normal = _cross(d01, _sub(points[i2], points[i0]))
    if _length(normal) <= tol * _length(d01):
        return []
    i3 = max(range(n), key=lambda i: abs(_dot(normal, _sub(points[i], points[i0]))))
    if abs(_dot(_unit(normal), _sub(points[i3], points[i0]))) <= tol:
        return []

    inside = _mul(_sum([points[i] for i in (i0, i1, i2, i3)]), 0.25)

    def plane(face):
        a, b, c = [points[i] for i in face]
        nrm = _cross(_sub(b, a), _sub(c, a))
        length = _length(nrm)
        return (_mul(nrm, 1.0 / length), a) if length > 0.0 else (None, a)

    def oriented(face):
        nrm, a = plane(face)
        if nrm is not None and _dot(nrm, _sub(inside, a)) > 0:
            return (face[0], face[2], face[1])
        return face

    faces = [oriented(f) for f in ((i0, i1, i2), (i0, i1, i3), (i0, i2, i3), (i1, i2, i3))]
    planes = dict((f, plane(f)) for f in faces)

    for p in range(n):
        if p in (i0, i1, i2, i3):
            continue
        point = points[p]
        visible = []
        for f in faces:
            nrm, a = planes[f]
            if nrm is not None and _dot(nrm, _sub(point, a)) > tol:
                visible.append(f)
        if not visible:
            continue
        edges = set()
        for f in visible:
            for e in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                edges.add(e)
        horizon = [e for e in edges if (e[1], e[0]) not in edges]
        visible_set = set(visible)
        faces = [f for f in faces if f not in visible_set]
        for f in visible:
            del planes[f]
        for u, v in horizon:
            f = (u, v, p)
            faces.append(f)
            planes[f] = plane(f)
    return faces


def _sum(points):
    total = (0.0, 0.0, 0.0)
    for p in points:
        total = _add(total, p)
    return total


# ---------------------------------------------------------------- Frame -> 메시

def _key(p, merge):
    return tuple(int(round(c / merge)) for c in p)


def _quantize(color, steps):
    # 깊이 색상처럼 연속적인 색을 몇 단계로 묶는다 (재질 수를 줄이기 위함)
    if not steps:
        return tuple(color)
    q = 255.0 / steps
    return tuple(int(round(c / q)) for c in color)


class FrameMesher(object):
    """
    tube_radius:  파이프 반지름 (Frame 좌표 단위)
    joint_radius: 꼭짓점 구 반지름 (0이면 꼭짓점 구를 만들지 않는다)
    segments:     원 둘레 분할 수
    color_steps:  색을 채널마다 몇 단계로 묶을지 (0 또는 None: 묶지 않음)
    """

    def __init__(self, tube_radius, joint_radius=None, segments=12, color_steps=12):
        if tube_radius <= 0:
            raise ValueError("tube_radius must be positive.")
        if segments < 3:
            raise ValueError("segments must be at least 3.")
        self.tube_radius = float(tube_radius)
        self.joint_radius = 2.0 * self.tube_radius if joint_radius is None else float(joint_radius)
        self.segments = int(segments)
        self.color_steps = color_steps
        self._parts = {}
        self._order = []
        self._members = {}

    def _part(self, kind, color, opacity=1.0):
        key = (kind, _quantize(color, self.color_steps), opacity)
        part = self._parts.get(key)
        if part is None:
            part = MeshPart("{}_{}".format(kind, len(self._order)), color, opacity)
            self._parts[key] = part
            self._order.append(key)
            self._members[key] = []
        self._members[key].append(color)
        return part

    def add_frame(self, frame, solid_opacity=None):
        """
        frame: fourd.scene.Frame
        solid_opacity: None이 아니면 선분 끝점들의 볼록 껍질을 그 불투명도의 솔리드로 추가한다
                       (단면 모드에서 단면 다면체)
        """
        merge = self.tube_radius * 1e-3
        joints = {}
        if self.joint_radius > 0:
            for p, color in frame.points:
                joints.setdefault(_key(p, merge), (p, color))

        elbows = {}
        for a, b, color in frame.lines:
            v, nrm, tri = tube(a, b, self.tube_radius, self.segments)
            if tri:
                self._part("edges", color).add(v, nrm, tri)
            for p in (a, b):
                k = _key(p, merge)
                if k not in joints:
                    elbows.setdefault(k, (p, color))

        for p, color in joints.values():
            self._part("joints", color).add(*sphere(p, self.joint_radius, self.segments))
        # 꼭짓점 구가 없는 끝: 파이프와 같은 굵기의 구로 이음매를 메운다
        elbow_segments = max(6, self.segments // 2 * 2)
        for p, color in elbows.values():
            self._part("edges", color).add(*sphere(p, self.tube_radius, elbow_segments))

        if solid_opacity is not None and frame.lines:
            self.add_solid([p for a, b, _ in frame.lines for p in (a, b)],
                           frame.lines[0][2], solid_opacity)
        return self

    def add_solid(self, points, color, opacity=1.0):
        # 점들의 볼록 껍질 (면마다 평평한 법선). 부피가 없으면 아무것도 하지 않는다
        merge = self.tube_radius * 1e-3
        unique = list(dict((_key(p, merge), p) for p in points).values())
        hull = convex_hull(unique)
        if not hull:
            return False
        vertices, normals, triangles = [], [], []
        for i, j, k in hull:
            a, b, c = unique[i], unique[j], unique[k]
            nrm = _cross(_sub(b, a), _sub(c, a))
            if _length(nrm) <= 0.0:
                continue
            nrm = _unit(nrm)
            base = len(vertices)
            vertices.extend((a, b, c))
            normals.extend((nrm, nrm, nrm))
            triangles.append((base, base + 1, base + 2))
        self._part("solid", color, opacity).add(vertices, normals, triangles)
        return True

    def parts(self):
        # 색으로 묶인 MeshPart 목록. 각 부분의 색은 묶인 원래 색들의 평균
        result = []
        for key in self._order:
            part = self._parts[key]
            members = self._members[key]
            part.color = tuple(int(round(sum(c[k] for c in members) / float(len(members)))) for k in range(3))
            result.append(part)
        return result


def frame_mesh(frame, tube_radius, joint_radius=None, segments=12, color_steps=12, solid_opacity=None):
    return FrameMesher(tube_radius, joint_radius, segments, color_steps).add_frame(frame, solid_opacity).parts()


# ---------------------------------------------------------------- 내보내기용 배치

def parts_bounds(parts):
    boxes = [b for b in (p.bounds() for p in parts) if b is not None]
    if not boxes:
        return None
    lower = tuple(min(b[0][k] for b in boxes) for k in range(3))
    upper = tuple(max(b[1][k] for b in boxes) for k in range(3))
    return lower, upper


def fit_parts(parts, size, on_floor=True):
    """
    가장 긴 변이 size가 되도록 크기를 맞추고, 가운데를 원점에 둔다.
    on_floor이면 바닥(z 최솟값)을 z = 0에 둔다 (VR/AR에서 바닥 위에 놓이도록).
    반환: (새 parts, 배율)
    """
    bounds = parts_bounds(parts)
    if bounds is None:
        return [], 1.0
    lower, upper = bounds
    longest = max(upper[k] - lower[k] for k in range(3))
    factor = 1.0 if longest <= 0 else float(size) / longest
    center = [(lower[k] + upper[k]) / 2.0 for k in range(3)]
    offset = [-center[0] * factor, -center[1] * factor,
              -lower[2] * factor if on_floor else -center[2] * factor]
    return [p.transformed(factor, offset) for p in parts], factor
