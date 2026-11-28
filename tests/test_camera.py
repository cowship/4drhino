import math

import pytest

from fourd.camera import Camera4D
from fourd.geometry import Point4D, Vector4D
from fourd.matrix import Matrix4D
from fourd.polytope import Tesseract
from fourd.rotation import PLANES, Rotation4D, plane_rotation_matrix


def _assert_orthogonal(m):
    product = m.transpose() * m
    for i in range(4):
        for j in range(4):
            assert product.data[i][j] == pytest.approx(1.0 if i == j else 0.0, abs=1e-12)


# plane_rotation_matrix

def test_plane_rotation_matrix_empty_is_identity():
    assert plane_rotation_matrix({}).data == Matrix4D.identity().data


def test_plane_rotation_matrix_single_plane_matches_rotation():
    expected = Rotation4D.coordinate_plane("yw", 0.7).get_rotation_matrix()
    for row, exp in zip(plane_rotation_matrix({"yw": 0.7}).data, expected.data):
        assert row == pytest.approx(exp)


def test_plane_rotation_matrix_order():
    # PLANES 순서: xy 먼저, xw 나중 -> R = R_xw * R_xy
    xy = Rotation4D.coordinate_plane("xy", 0.4).get_rotation_matrix()
    xw = Rotation4D.coordinate_plane("xw", 0.9).get_rotation_matrix()
    result = plane_rotation_matrix({"xw": 0.9, "xy": 0.4})
    for row, expected in zip(result.data, (xw * xy).data):
        assert row == pytest.approx(expected)


def test_plane_rotation_matrix_all_planes_orthogonal():
    m = plane_rotation_matrix(dict((p, 0.3 * (i + 1)) for i, p in enumerate(PLANES)))
    _assert_orthogonal(m)
    assert m.determinant() == pytest.approx(1.0)


def test_plane_rotation_matrix_invalid():
    with pytest.raises(TypeError):
        plane_rotation_matrix([("xw", 1.0)])
    with pytest.raises(ValueError):
        plane_rotation_matrix({"wx": 1.0})
    with pytest.raises(TypeError):
        plane_rotation_matrix({"xw": "1"})


# Camera4D

def test_default_camera_is_identity():
    camera = Camera4D()
    p = Point4D([1, -2, 3, 0.5])
    assert camera.to_view_point(p).data == pytest.approx(p.data)


def test_camera_target_translates():
    camera = Camera4D(target=Point4D([1, 1, 1, 1]))
    assert camera.to_view_point(Point4D([1, 1, 1, 1])).data == pytest.approx([0, 0, 0, 0])
    assert camera.to_view_point(Point4D([2, 1, 1, 3])).data == pytest.approx([1, 0, 0, 2])


def test_camera_view_and_world_are_inverse():
    camera = Camera4D.from_plane_angles({"xw": 0.4, "yz": -1.2, "zw": 2.0}, Point4D([1, 2, -1, 0.5]))
    p = Point4D([0.3, -4, 2, 1])
    back = camera.to_world_point(camera.to_view_point(p))
    assert back.data == pytest.approx(p.data)


def test_camera_preserves_distances():
    camera = Camera4D.from_plane_angles({"xy": 0.2, "yw": 1.1}, Point4D([3, 0, 0, -1]))
    a, b = Point4D([1, 2, 3, 4]), Point4D([-1, 0, 2, -3])
    assert camera.to_view_point(a).distance_to(camera.to_view_point(b)) == pytest.approx(a.distance_to(b))


def test_observer_rotation_is_inverse_of_object_rotation():
    # 관찰자를 R만큼 돌리면 관찰자 좌표에서는 물체가 R^-1만큼 돈 것처럼 보인다
    rotation = Rotation4D.coordinate_plane("xw", 0.6)
    camera = Camera4D().rotated(rotation)
    p = Point4D([1, 2, 0, 0])
    inverse = Rotation4D.coordinate_plane("xw", -0.6)
    assert camera.to_view_point(p).data == pytest.approx(inverse.rotate_point(p).data)


def test_xw_quarter_turn_shows_w_axis():
    # xw 평면으로 90도 돈 관찰자에게는 월드의 w축이 화면의 x축으로 보인다
    camera = Camera4D.from_plane_angles({"xw": math.pi / 2})
    assert camera.to_view_point(Point4D([0, 0, 0, 1])).data == pytest.approx([1, 0, 0, 0], abs=1e-12)
    assert camera.view_direction().data == pytest.approx([1, 0, 0, 0], abs=1e-12)


def test_rotated_local_vs_world():
    base = Camera4D.from_plane_angles({"xy": math.pi / 2})
    r = Rotation4D.coordinate_plane("xw", 0.5)
    local = base.rotated(r).orientation
    world = base.rotated(r, local=False).orientation
    base_m = base.orientation
    rm = r.get_rotation_matrix()
    for row, expected in zip(local.data, (base_m * rm).data):
        assert row == pytest.approx(expected)
    for row, expected in zip(world.data, (rm * base_m).data):
        assert row == pytest.approx(expected)


def test_full_turn_restores_camera():
    camera = Camera4D().rotated(Rotation4D.coordinate_plane("zw", 2 * math.pi))
    for row, expected in zip(camera.orientation.data, Matrix4D.identity().data):
        assert row == pytest.approx(expected, abs=1e-12)


def test_many_small_rotations_stay_orthogonal():
    camera = Camera4D()
    step = Rotation4D(Vector4D([1, 2, 0, 1]), Vector4D([0, 1, 3, -1]), 0.013, 0.007)
    for _ in range(2000):
        camera = camera.rotated(step)
    _assert_orthogonal(camera.orientation)


def test_eye_position():
    camera = Camera4D.from_plane_angles({"xw": math.pi / 2}, Point4D([1, 0, 0, 0]))
    # 관찰자 w축 = 월드 -x 방향
    assert camera.eye_position(4.0).data == pytest.approx([-3, 0, 0, 0], abs=1e-12)


def test_to_view_polytope_keeps_edges():
    camera = Camera4D.from_plane_angles({"yw": 0.3}, Point4D([0, 0, 0, 1]))
    t = Tesseract()
    view = camera.to_view(t)
    assert view.edges == t.edges
    for v, w in zip(t.vertices, view.vertices):
        assert w.data == pytest.approx(camera.to_view_point(v).data)


def test_camera_is_immutable_value():
    target = Point4D([1, 0, 0, 0])
    camera = Camera4D(target)
    target.data[0] = 9
    assert camera.target.data == [1, 0, 0, 0]
    moved = camera.with_target(Point4D([0, 1, 0, 0]))
    assert camera.target.data == [1, 0, 0, 0]
    assert moved.target.data == [0, 1, 0, 0]


def test_camera_invalid_arguments():
    with pytest.raises(TypeError):
        Camera4D(target=[0, 0, 0, 0])
    with pytest.raises(TypeError):
        Camera4D(orientation=[[1, 0, 0, 0]] * 4)
    with pytest.raises(ValueError):
        Camera4D(orientation=2 * Matrix4D.identity())
    reflection = Matrix4D([[-1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
    with pytest.raises(ValueError):
        Camera4D(orientation=reflection)
    with pytest.raises(TypeError):
        Camera4D().rotated("xw")
    with pytest.raises(ValueError):
        Camera4D().rotated(2 * Matrix4D.identity())
    with pytest.raises(TypeError):
        Camera4D().to_view_point(Vector4D([0, 0, 0, 0]))
    with pytest.raises(TypeError):
        Camera4D().eye_position("4")
