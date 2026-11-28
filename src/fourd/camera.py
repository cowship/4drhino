# -*- coding: utf-8 -*-
"""
4D 관찰자(카메라).

관찰자는 기준점(target)과 방향(orientation)으로 정해진다.

  - target:      관찰자 좌표계의 원점이 되는 월드 좌표의 점. 투영면(w = 0)이 이 점을 지난다.
                 보통 도형의 중심에 두어 관찰자가 도형 주위를 도는(orbit) 형태가 된다.
  - orientation: 열벡터가 관찰자 축(x, y, z, w)을 월드 좌표로 나타낸 직교 행렬 (det = +1).
                 w 열이 관찰자가 바라보는 방향의 반대(눈 쪽)를 가리킨다.
                 원근 투영의 눈은 target + d * (w 축) 에 있다.

월드 좌표 p -> 관찰자 좌표:  v = O^T (p - target)
관찰자 좌표 v -> 월드 좌표:  p = O v + target

물체의 회전(Scene의 motion / object_orientation)과 관찰자의 회전(Camera4D)은 서로 독립이다.
관찰자를 R만큼 돌리는 것은 화면에서 보면 세계를 R^-1만큼 돌리는 것과 같다.
"""

from .geometry import Point4D, Vector4D
from .matrix import Matrix4D
from .polytope import Polytope
from .rotation import Rotation4D, plane_rotation_matrix

# 방향 행렬의 직교성 검사 허용 오차
_ORTHOGONAL_TOLERANCE = 1e-6


def _check_orientation(matrix):
    if not isinstance(matrix, Matrix4D):
        raise TypeError("The orientation must be an instance of Matrix4D.")
    product = matrix.transpose() * matrix
    for i in range(4):
        for j in range(4):
            expected = 1.0 if i == j else 0.0
            if abs(product.data[i][j] - expected) > _ORTHOGONAL_TOLERANCE:
                raise ValueError("The orientation must be an orthogonal matrix.")
    if matrix.determinant() < 0:
        raise ValueError("The orientation must be a rotation (determinant +1), not a reflection.")


def _orthonormalized(matrix):
    # 열벡터를 Gram-Schmidt로 다시 정규직교화한다 (작은 회전을 반복해 쌓인 수치 오차 제거)
    columns = [[float(matrix.data[r][c]) for r in range(4)] for c in range(4)]
    basis = []
    for col in columns:
        for b in basis:
            dot = sum(col[k] * b[k] for k in range(4))
            col = [col[k] - dot * b[k] for k in range(4)]
        norm = sum(x * x for x in col) ** 0.5
        if norm == 0:
            raise ValueError("The orientation columns are linearly dependent.")
        basis.append([x / norm for x in col])
    return Matrix4D([[basis[c][r] for c in range(4)] for r in range(4)])


def _as_matrix(rotation):
    if isinstance(rotation, Rotation4D):
        return rotation.get_rotation_matrix()
    if isinstance(rotation, Matrix4D):
        _check_orientation(rotation)
        return rotation
    raise TypeError("The rotation must be a Rotation4D or a rotation Matrix4D.")


class Camera4D(object):
    """
    target:      Point4D (기본: 원점)
    orientation: Matrix4D (기본: 단위행렬 -> 관찰자 좌표 = 월드 좌표 - target)

    Camera4D는 바꾸지 않는(immutable) 값으로 다룬다. rotated, with_* 는 새 카메라를 돌려준다.
    """

    def __init__(self, target=None, orientation=None):
        if target is None:
            target = Point4D([0.0, 0.0, 0.0, 0.0])
        if not isinstance(target, Point4D):
            raise TypeError("The target must be an instance of Point4D.")
        if orientation is None:
            orientation = Matrix4D.identity()
        _check_orientation(orientation)
        self.target = Point4D(list(target.data))
        self.orientation = _orthonormalized(orientation)
        self._inverse = self.orientation.transpose()

    def __repr__(self):
        return "Camera4D(target={}, orientation={})".format(self.target, self.orientation)

    # 좌표 평면별 각도로 방향을 정한 카메라. 예: Camera4D.from_plane_angles({"xw": 0.3})
    @classmethod
    def from_plane_angles(cls, angles, target=None):
        return cls(target, plane_rotation_matrix(angles))

    # 관찰자 축 (x, y, z, w)을 월드 좌표의 단위 벡터로
    def axes(self):
        return tuple(Vector4D([self.orientation.data[r][c] for r in range(4)]) for c in range(4))

    # 관찰자가 바라보는 방향 (-w 축)
    def view_direction(self):
        return -self.axes()[3]

    # 원근 투영에서 눈의 월드 좌표 (눈은 관찰자 좌표 w = eye_distance 에 있다)
    def eye_position(self, eye_distance):
        if not isinstance(eye_distance, (int, float)) or isinstance(eye_distance, bool):
            raise TypeError("eye_distance must be a number.")
        return self.to_world_point(Point4D([0.0, 0.0, 0.0, float(eye_distance)]))

    def to_view_point(self, point):
        if not isinstance(point, Point4D):
            raise TypeError("The point must be an instance of Point4D.")
        return self._inverse * Point4D([point.data[k] - self.target.data[k] for k in range(4)])

    def to_world_point(self, point):
        if not isinstance(point, Point4D):
            raise TypeError("The point must be an instance of Point4D.")
        return (self.orientation * point) + Vector4D(list(self.target.data))

    # 도형 전체를 관찰자 좌표로
    def to_view(self, polytope):
        if not isinstance(polytope, Polytope):
            raise TypeError("The input must be an instance of Polytope.")
        return polytope.translate(Vector4D([-c for c in self.target.data])).transform(self._inverse)

    def with_target(self, target):
        return Camera4D(target, self.orientation)

    def with_orientation(self, orientation):
        return Camera4D(self.target, orientation)

    def rotated(self, rotation, local=True):
        """
        관찰자를 target 중심으로 돌린 새 카메라.

        local=True:  회전 평면을 관찰자 자신의 축으로 해석한다 (O' = O * R).
                     예: "xw" 회전은 항상 화면의 x축과 관찰자의 깊이(w) 방향 사이에서 돈다.
        local=False: 회전 평면을 월드 축으로 해석한다 (O' = R * O).
        """
        matrix = _as_matrix(rotation)
        if local:
            return Camera4D(self.target, self.orientation * matrix)
        return Camera4D(self.target, matrix * self.orientation)
