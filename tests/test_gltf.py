import struct

import pytest

from fourd import gltf
from fourd.mesh import MeshPart, sphere


def _part(name, color, opacity=1.0, center=(0, 0, 0)):
    part = MeshPart(name, color, opacity)
    part.add(*sphere(center, 1.0, 8))
    return part


def _accessor_values(document, binary, index):
    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    size = {"VEC3": 3, "SCALAR": 1}[accessor["type"]]
    code = {gltf.FLOAT: "f", gltf.UNSIGNED_SHORT: "H", gltf.UNSIGNED_INT: "I"}[accessor["componentType"]]
    count = accessor["count"] * size
    start = view["byteOffset"]
    assert view["byteLength"] == count * struct.calcsize(code)
    return struct.unpack("<{}{}".format(count, code), bytes(binary[start:start + view["byteLength"]]))


def test_glb_layout_and_round_trip():
    parts = [_part("edges_0", (255, 0, 0)), _part("solid_1", (0, 128, 0), 0.4, center=(0, 0, 5))]
    data = gltf.glb_bytes(parts, name="test")
    assert len(data) % 4 == 0
    document, binary = gltf.read_glb(data)

    assert document["asset"]["version"] == "2.0"
    assert document["buffers"][0]["byteLength"] == len(binary)
    primitives = document["meshes"][0]["primitives"]
    assert len(primitives) == 2
    for view in document["bufferViews"]:
        assert view["byteOffset"] % 4 == 0
        assert view["byteOffset"] + view["byteLength"] <= len(binary)

    opaque, clear = document["materials"]
    assert opaque["pbrMetallicRoughness"]["baseColorFactor"] == pytest.approx([1.0, 0.0, 0.0, 1.0])
    assert "alphaMode" not in opaque
    assert clear["alphaMode"] == "BLEND" and clear["doubleSided"]
    assert clear["pbrMetallicRoughness"]["baseColorFactor"][1] == pytest.approx(gltf.srgb_to_linear(128))
    assert clear["pbrMetallicRoughness"]["baseColorFactor"][3] == pytest.approx(0.4)

    # 두 번째 부분(z = 5에 있는 구)은 Y-up에서 y = 5 근처
    position = primitives[1]["attributes"]["POSITION"]
    accessor = document["accessors"][position]
    assert accessor["min"][1] == pytest.approx(4.0) and accessor["max"][1] == pytest.approx(6.0)
    values = _accessor_values(document, binary, position)
    ys = values[1::3]
    assert min(ys) == accessor["min"][1] and max(ys) == accessor["max"][1]

    indices = _accessor_values(document, binary, primitives[0]["indices"])
    assert len(indices) == 3 * len(parts[0].triangles)
    assert max(indices) < len(parts[0].vertices)


def test_z_up_to_y_up_keeps_handedness():
    x, y, z = gltf.z_up_to_y_up((1, 0, 0)), gltf.z_up_to_y_up((0, 1, 0)), gltf.z_up_to_y_up((0, 0, 1))
    assert z == (0, 1, 0)
    cross = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
    assert cross == z


def test_large_mesh_uses_32_bit_indices():
    part = MeshPart("big", (10, 10, 10))
    n = 70000
    part.vertices = [(float(i), 0.0, 0.0) for i in range(n)]
    part.normals = [(0.0, 0.0, 1.0)] * n
    part.triangles = [(0, n - 2, n - 1)]
    document, _ = gltf.read_glb(gltf.glb_bytes([part]))
    assert document["accessors"][2]["componentType"] == gltf.UNSIGNED_INT


def test_empty_export_is_an_error():
    with pytest.raises(ValueError):
        gltf.glb_bytes([MeshPart("empty", (0, 0, 0))])


def test_write_glb(tmp_path):
    path = tmp_path / "shape.glb"
    size = gltf.write_glb([_part("p", (1, 2, 3))], str(path))
    assert path.stat().st_size == size
    gltf.read_glb(path.read_bytes())


def test_read_glb_rejects_other_files():
    with pytest.raises(ValueError):
        gltf.read_glb(b"not a glb file at all")
