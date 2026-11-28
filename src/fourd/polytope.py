# -*- coding: utf-8 -*-

from .geometry import Point4D, Vector4D
from .matrix import Matrix4D


class Polytope(object):
    """
    꼭짓점과 모서리로 이루어진 4차원 도형(wireframe).

    vertices: Point4D 리스트
    edges:    꼭짓점 인덱스 쌍 (i, j) 리스트. 내부적으로 i < j 로 정규화하여 저장한다.

    convex:   볼록 다포체인지. True이면 2차원 면(faces)을 자동으로 찾아 단면(section)에 쓴다.
              볼록이 아닌 도형은 False로 두면 단면에서 모서리와의 교점만 표시한다.

    변환 메서드(transform, translate)는 원본을 바꾸지 않고 새 Polytope를 반환한다.
    애니메이션에서는 원본 도형을 그대로 두고 프레임마다 변환 결과만 새로 만들면 된다.
    """

    # 꼭짓점을 점으로 그릴지 (Hypersphere처럼 꼭짓점이 곡선을 나눈 점일 뿐이면 False)
    draw_vertices = True

    def __init__(self, vertices, edges, convex=True):
        if not isinstance(vertices, list) or not all(isinstance(v, Point4D) for v in vertices):
            raise TypeError("Vertices must be a list of Point4D.")
        if not isinstance(edges, list):
            raise TypeError("Edges must be a list of index pairs.")

        count = len(vertices)
        normalized = []
        seen = set()
        for edge in edges:
            if not isinstance(edge, (list, tuple)) or len(edge) != 2 \
                    or not all(isinstance(i, int) and not isinstance(i, bool) for i in edge):
                raise TypeError("Each edge must be a pair of vertex indices.")
            i, j = edge
            if not (0 <= i < count) or not (0 <= j < count):
                raise IndexError("Edge {} refers to a missing vertex.".format(tuple(edge)))
            if i == j:
                raise ValueError("Edge {} connects a vertex to itself.".format(tuple(edge)))
            key = (min(i, j), max(i, j))
            if key in seen:
                raise ValueError("Duplicate edge {}.".format(key))
            seen.add(key)
            normalized.append(key)

        self.vertices = [Point4D(v.data) for v in vertices]
        self.edges = normalized
        self.convex = bool(convex)
        self._faces = None

    def __repr__(self):
        return "{}({} vertices, {} edges)".format(
            type(self).__name__, len(self.vertices), len(self.edges))

    def vertex_count(self):
        return len(self.vertices)

    def edge_count(self):
        return len(self.edges)

    # 각 모서리를 양 끝점 (Point4D, Point4D) 쌍으로 반환(렌더러용)
    def edge_segments(self):
        return [(self.vertices[i], self.vertices[j]) for i, j in self.edges]

    # 꼭짓점 i에 연결된 꼭짓점 인덱스 목록
    def neighbors(self, index):
        if not (0 <= index < len(self.vertices)):
            raise IndexError("Vertex index out of range.")
        result = []
        for i, j in self.edges:
            if i == index:
                result.append(j)
            elif j == index:
                result.append(i)
        return sorted(result)

    # 꼭짓점들의 무게중심
    def centroid(self):
        if not self.vertices:
            raise ValueError("Cannot compute the centroid of an empty polytope.")
        n = float(len(self.vertices))
        return Point4D([sum(v.data[k] for v in self.vertices) / n for k in range(4)])

    # 모든 꼭짓점에 행렬을 적용한 새 도형(원점 기준 선형변환)
    # 예: polytope.transform(rotation.get_rotation_matrix())
    def transform(self, matrix):
        if not isinstance(matrix, Matrix4D):
            raise TypeError("The matrix must be an instance of Matrix4D.")
        return self._with_vertices([matrix * v for v in self.vertices])

    # 모든 꼭짓점을 벡터만큼 평행이동한 새 도형
    def translate(self, vector):
        if not isinstance(vector, Vector4D):
            raise TypeError("The vector must be an instance of Vector4D.")
        return self._with_vertices([v + vector for v in self.vertices])

    # 2차원 면 목록 (각 면은 경계 순서대로 정렬된 꼭짓점 인덱스 튜플). 볼록이 아니면 빈 목록
    # 처음 한 번 계산하고 기억한다. 회전/평행이동해도 면 구조는 같으므로 변환 결과에도 물려준다
    def faces(self):
        if self._faces is None:
            if self.convex:
                from .section import find_faces
                self._faces = find_faces([v.data for v in self.vertices], self.edges)
            else:
                self._faces = []
        return list(self._faces)

    def face_count(self):
        return len(self.faces())

    # 관찰자 좌표로 옮긴 같은 도형(view)을 초평면 w = offset 으로 자른 단면
    # center_view: 도형 중심의 관찰자 좌표 (Hypersphere처럼 해석적으로 자르는 도형이 쓴다)
    # 반환: (segments, points), fourd.section.section_polytope 참고
    def section(self, view, center_view, offset):
        from .section import section_polytope
        return section_polytope([v.data for v in view.vertices], view.edges, self.faces(), offset)

    # 같은 모서리 구조에 꼭짓점만 바꾼 새 도형
    def _with_vertices(self, vertices):
        result = Polytope.__new__(Polytope)
        result.vertices = vertices
        result.edges = list(self.edges)
        result.convex = self.convex
        result._faces = self._faces
        return result


# 가장 짧은 거리(상대 오차 tolerance 이내)에 있는 꼭짓점 쌍을 모서리로 잇는다
# 정다포체처럼 모든 모서리 길이가 같은 도형에 쓴다
def shortest_edges(vertices, tolerance=1e-6):
    if not isinstance(vertices, list) or not all(isinstance(v, Point4D) for v in vertices):
        raise TypeError("Vertices must be a list of Point4D.")
    pairs = []
    shortest = None
    for i in range(len(vertices)):
        for j in range(i + 1, len(vertices)):
            d = vertices[i].distance_to(vertices[j])
            if d == 0:
                raise ValueError("Vertices {} and {} coincide.".format(i, j))
            pairs.append((d, i, j))
            if shortest is None or d < shortest:
                shortest = d
    if shortest is None:
        return []
    return [(i, j) for d, i, j in pairs if d <= shortest * (1 + tolerance)]


class Tesseract(Polytope):
    """
    4차원 초입방체(hypercube).

    size:   한 변의 길이 (기본값 2.0 -> 꼭짓점 좌표가 +-1)
    center: 중심점 (기본값 원점)

    꼭짓점 번호 i의 비트 k가 1이면 k번째 좌표(x, y, z, w 순)가 +size/2, 0이면 -size/2.
    좌표가 정확히 하나만 다른 두 꼭짓점(번호가 비트 하나만 다른 쌍)이 모서리로 연결된다.
    -> 꼭짓점 2^4 = 16개, 모서리 16 * 4 / 2 = 32개
    """

    def __init__(self, size=2.0, center=None):
        if not isinstance(size, (int, float)) or isinstance(size, bool):
            raise TypeError("Size must be a number.")
        if size <= 0:
            raise ValueError("Size must be positive.")
        if center is None:
            center = Point4D([0.0, 0.0, 0.0, 0.0])
        if not isinstance(center, Point4D):
            raise TypeError("Center must be an instance of Point4D.")

        half = size / 2.0
        vertices = []
        for i in range(16):
            vertices.append(Point4D([
                center.data[k] + (half if (i >> k) & 1 else -half) for k in range(4)
            ]))

        edges = []
        for i in range(16):
            for k in range(4):
                j = i ^ (1 << k)
                if i < j:
                    edges.append((i, j))

        Polytope.__init__(self, vertices, edges)
        self.size = float(size)
        self.center = Point4D(center.data)
