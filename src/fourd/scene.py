# -*- coding: utf-8 -*-
"""
장면(Scene): 도형 + 회전 운동 + 투영 -> 한 프레임에 그릴 3D 선분과 점.

Rhino에 의존하지 않는다. 렌더러는 Scene.frame(t)이 돌려준 Frame을 그리기만 한다.

파이프라인:
    도형 --(중심 기준 회전: 수동 방향 object_orientation, 그다음 시간 t의 motion)--> 월드 좌표
         --(관찰자 변환: camera, 시간 t의 camera_motion)--> 관찰자 좌표
         --(투영 4D -> 3D)--> 선분                     (display = "projection")
           또는 (초평면 w = 중심 + section_offset 단면)    (display = "section")
         --(배율, 색상)--> Frame
"""

from .camera import Camera4D
from .geometry import Point4D, Vector4D
from .matrix import Matrix4D
from .polytope import Polytope
from .projection import OrthographicProjection, Projection
from .rotation import Rotation4D, plane_rotation_matrix

# 기본 색상 (R, G, B)
NEAR_COLOR = (230, 70, 40)     # 관찰자에 가까운 쪽(w 큼): 붉은색
FAR_COLOR = (40, 110, 230)     # 관찰자에서 먼 쪽(w 작음): 푸른색
BASE_COLOR = (20, 20, 20)      # 깊이 색상을 끌 때의 단색
SECTION_COLOR = (30, 150, 90)  # 단면 다면체의 색

DISPLAY_MODES = ("projection", "section")


def _check_color(name, color):
    if not isinstance(color, (list, tuple)) or len(color) != 3 or \
            not all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in color):
        raise ValueError("{} must be three integers between 0 and 255.".format(name))
    return tuple(color)


def _check_number(name, value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError("{} must be a number.".format(name))
    return float(value)


class RotationMotion(object):
    """
    시간에 따라 일정한 각속도로 도는 이중 회전.

    speed1: 회전 평면에서의 각속도 (rad/s)
    speed2: 그 직교 평면에서의 각속도 (rad/s, 기본값 0 -> 단순 회전)
    start_time: 회전각이 0인 시각(초). 재생 중에 운동을 바꿀 때 그 시각부터 새로 돌게 한다
    """

    def __init__(self, plane_vector1, plane_vector2, speed1, speed2=0.0, start_time=0.0):
        self.speed1 = _check_number("speed1", speed1)
        self.speed2 = _check_number("speed2", speed2)
        self.start_time = _check_number("start_time", start_time)
        # 평면 벡터 검증은 Rotation4D에 맡긴다
        Rotation4D(plane_vector1, plane_vector2, 0.0, 0.0)
        self.plane_vector1 = Vector4D(plane_vector1.data)
        self.plane_vector2 = Vector4D(plane_vector2.data)

    @classmethod
    def coordinate_plane(cls, plane, speed1, speed2=0.0, start_time=0.0):
        base = Rotation4D.coordinate_plane(plane, 0.0)
        return cls(base.u1, base.u2, speed1, speed2, start_time)

    # 시각 t(초)에서의 회전
    def at(self, t):
        dt = _check_number("t", t) - self.start_time
        return Rotation4D(self.plane_vector1, self.plane_vector2, self.speed1 * dt, self.speed2 * dt)


class Frame(object):
    """
    한 프레임에 그릴 내용.

    lines:  [((x, y, z), (x, y, z), (r, g, b)), ...]
    points: [((x, y, z), (r, g, b)), ...]
    """

    def __init__(self, lines, points):
        self.lines = lines
        self.points = points

    def __repr__(self):
        return "Frame({} lines, {} points)".format(len(self.lines), len(self.points))

    # 모든 좌표를 감싸는 축 정렬 상자 ((min x, y, z), (max x, y, z)). 비어 있으면 None
    def bounds(self):
        coords = []
        for start, end, _ in self.lines:
            coords.append(start)
            coords.append(end)
        for point, _ in self.points:
            coords.append(point)
        if not coords:
            return None
        lower = tuple(min(c[k] for c in coords) for k in range(3))
        upper = tuple(max(c[k] for c in coords) for k in range(3))
        return lower, upper


class Scene(object):
    """
    polytope:        그릴 도형
    motion:          RotationMotion (None이면 회전하지 않음). 도형의 무게중심을 기준으로 돈다
    camera:          Camera4D 관찰자 (기본: 원점, 단위 방향 -> 관찰자 좌표 = 월드 좌표)
    camera_motion:   RotationMotion. 관찰자가 시간에 따라 target 주위를 돈다 (관찰자 축 기준)
    object_orientation: 시간과 무관하게 도형에 먼저 적용할 회전 행렬 (수동 조작용, 기본: 단위행렬)
    section_offset:  None이면 투영해서 그린다. 숫자이면 관찰자 좌표의 초평면
                     w = (도형 중심의 w) + section_offset 으로 자른 3차원 단면을 그린다
    projection:      OrthographicProjection 또는 PerspectiveProjection (기본: 직교)
    scale:           투영 결과에 곱할 배율 (Rhino 단위에 맞추기 위함)
    depth_coloring:  True이면 w 깊이에 따라 FAR_COLOR -> NEAR_COLOR로 색을 칠한다
    show_vertices:   True이면 꼭짓점도 점으로 그린다
    """

    def __init__(self, polytope, motion=None, projection=None, scale=1.0,
                 depth_coloring=True, show_vertices=True,
                 near_color=NEAR_COLOR, far_color=FAR_COLOR, base_color=BASE_COLOR,
                 camera=None, camera_motion=None, object_orientation=None,
                 section_offset=None, section_color=SECTION_COLOR):
        self.scale = _check_number("scale", scale)
        if self.scale <= 0:
            raise ValueError("Scale must be positive.")

        self.set_polytope(polytope)
        self.set_section(section_offset)
        self.section_color = _check_color("section_color", section_color)
        self.set_motion(motion)
        self.set_projection(projection)
        self.set_camera(camera)
        self.set_camera_motion(camera_motion)
        self.set_object_orientation(object_orientation)
        self.depth_coloring = bool(depth_coloring)
        self.show_vertices = bool(show_vertices)
        self.near_color = _check_color("near_color", near_color)
        self.far_color = _check_color("far_color", far_color)
        self.base_color = _check_color("base_color", base_color)

    # ------------------------------------------------------------ 설정 변경 (조작 UI용)

    # 그릴 도형을 바꾼다. 회전 중심(무게중심)과 색상 기준 반지름도 다시 계산한다
    def set_polytope(self, polytope):
        if not isinstance(polytope, Polytope):
            raise TypeError("The polytope must be an instance of Polytope.")
        self.polytope = polytope
        self.pivot = polytope.centroid() if polytope.vertices else Point4D([0, 0, 0, 0])
        self.radius = max([v.distance_to(self.pivot) for v in polytope.vertices] or [0.0])

    # None: 투영, 숫자: 도형 중심에서 관찰자 w 방향으로 그만큼 떨어진 초평면의 단면
    def set_section(self, offset):
        self.section_offset = None if offset is None else _check_number("section_offset", offset)

    @property
    def display(self):
        return "projection" if self.section_offset is None else "section"

    def set_motion(self, motion):
        if motion is not None and not isinstance(motion, RotationMotion):
            raise TypeError("The motion must be an instance of RotationMotion.")
        self.motion = motion

    def set_projection(self, projection):
        if projection is None:
            projection = OrthographicProjection()
        if not isinstance(projection, Projection):
            raise TypeError("The projection must be a projection instance.")
        self.projection = projection

    def set_camera(self, camera):
        if camera is None:
            camera = Camera4D()
        if not isinstance(camera, Camera4D):
            raise TypeError("The camera must be an instance of Camera4D.")
        self.camera = camera

    def set_camera_motion(self, motion):
        if motion is not None and not isinstance(motion, RotationMotion):
            raise TypeError("The camera motion must be an instance of RotationMotion.")
        self.camera_motion = motion

    def set_object_orientation(self, matrix):
        if matrix is None:
            matrix = Matrix4D.identity()
        # 직교성 검사는 Camera4D와 같은 규칙을 쓴다
        Camera4D(orientation=matrix)
        self.object_orientation = Matrix4D(matrix.data)

    # 좌표 평면별 각도(라디안)로 도형의 수동 방향을 정한다. 예: {"xw": 0.5}
    def set_object_angles(self, angles):
        self.object_orientation = plane_rotation_matrix(angles)

    # 좌표 평면별 각도(라디안)로 관찰자 방향을 정한다 (target은 그대로)
    def set_observer_angles(self, angles):
        self.camera = self.camera.with_orientation(plane_rotation_matrix(angles))

    # ------------------------------------------------------------ 프레임 계산

    # 시각 t에서 회전한 도형(월드 좌표)
    def posed_polytope(self, t):
        matrix = self.object_orientation
        if self.motion is not None:
            matrix = self.motion.at(t).get_rotation_matrix() * matrix
        to_origin = Vector4D([-c for c in self.pivot.data])
        back = Vector4D(list(self.pivot.data))
        return self.polytope.translate(to_origin).transform(matrix).translate(back)

    # 시각 t의 관찰자
    def camera_at(self, t=0.0):
        if self.camera_motion is None:
            return self.camera
        return self.camera.rotated(self.camera_motion.at(t))

    # 월드 좌표 -> 시각 t 관찰자 좌표
    def to_view_space(self, polytope, t=0.0):
        return self.camera_at(t).to_view(polytope)

    # w 깊이에 따른 색.
    # center: 도형 중심의 관찰자 좌표 w (기본: 시각 0 관찰자 기준). 색 범위는 center +- radius로,
    # 어떻게 회전해도 변하지 않는다
    def color_at(self, w, center=None):
        if not self.depth_coloring:
            return self.base_color
        if center is None:
            center = self.camera_at(0.0).to_view_point(self.pivot).data[3]
        w_min = center - self.radius
        span = 2.0 * self.radius
        s = 0.5 if span <= 0 else (w - w_min) / span
        s = max(0.0, min(1.0, s))
        return tuple(int(round(f + (n - f) * s)) for f, n in zip(self.far_color, self.near_color))

    def _scaled(self, p):
        return (p[0] * self.scale, p[1] * self.scale, p[2] * self.scale)

    # 시각 t(초)의 프레임
    def frame(self, t=0.0):
        camera = self.camera_at(t)
        view = camera.to_view(self.posed_polytope(t))
        center_view = camera.to_view_point(self.pivot)
        if self.section_offset is not None:
            return self._section_frame(view, center_view)
        center = center_view.data[3]
        result = self.projection.project(view)

        lines = []
        for s in result.segments:
            color = self.color_at((s.start_w + s.end_w) / 2.0, center)
            lines.append((self._scaled(s.start), self._scaled(s.end), color))

        points = []
        if self.show_vertices and self.polytope.draw_vertices:
            for v in view.vertices:
                if self.projection.is_visible(v):
                    points.append((self._scaled(self.projection.project_point(v)), self.color_at(v.data[3], center)))
        return Frame(lines, points)

    # 단면 모드의 프레임: 단면 다면체의 모서리와 꼭짓점
    def _section_frame(self, view, center_view):
        segments, points = self.polytope.section(view, center_view, center_view.data[3] + self.section_offset)
        color = self.section_color
        lines = [(self._scaled(a), self._scaled(b), color) for a, b in segments]
        dots = [(self._scaled(p), color) for p in points] if self.show_vertices else []
        return Frame(lines, dots)
