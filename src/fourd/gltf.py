# -*- coding: utf-8 -*-
"""
MeshPart 목록 -> glTF 2.0 바이너리(.glb). 외부 라이브러리 없이 struct와 json만 쓴다.

GLB는 VR 기기(Meta Quest 브라우저, WebXR 뷰어), three.js, Blender, Unity(glTFast) 등에서 바로 열린다.

  - glTF는 Y-up, 미터 단위다. 입력은 Rhino와 같은 Z-up이므로 (x, y, z) -> (x, z, -y)로 바꾼다
    (크기 맞추기는 mesh.fit_parts로 먼저 한다)
  - MeshPart 하나가 primitive 하나와 재질 하나가 된다 (PBR, 금속성 0)
  - 불투명도가 1보다 작으면 alphaMode BLEND, 양면 표시

IronPython 2.7과 Python 3에서 모두 동작한다.
"""

import json
import struct

FLOAT = 5126
UNSIGNED_SHORT = 5123
UNSIGNED_INT = 5125
ARRAY_BUFFER = 34962
ELEMENT_ARRAY_BUFFER = 34963
TRIANGLES = 4

GLB_MAGIC = 0x46546C67      # "glTF"
CHUNK_JSON = 0x4E4F534A     # "JSON"
CHUNK_BIN = 0x004E4942      # "BIN\0"


def srgb_to_linear(c):
    # 0~255 sRGB -> 0~1 선형 (glTF의 baseColorFactor는 선형 색 공간)
    s = c / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def z_up_to_y_up(p):
    return (p[0], p[2], -p[1])


def _pad(buf, multiple, fill):
    while len(buf) % multiple:
        buf.extend(fill)


# 값이 아주 많을 때 한 번에 수십만 개 인자를 넘기지 않도록 나눠서 pack 한다 (IronPython 대비)
_CHUNK = 4096


def _pack(code, values):
    out = bytearray()
    for start in range(0, len(values), _CHUNK):
        block = values[start:start + _CHUNK]
        out.extend(struct.pack("<{}{}".format(len(block), code), *block))
    return out


def _floats(values):
    return _pack("f", values)


def glb_bytes(parts, name="fourd", generator="4drhino"):
    """
    parts: fourd.mesh.MeshPart 목록 (Z-up 좌표)
    반환: GLB 파일 내용 (bytearray)
    """
    parts = [p for p in parts if p.triangles]
    if not parts:
        raise ValueError("Nothing to export: the mesh is empty.")

    binary = bytearray()
    buffer_views, accessors, materials, primitives = [], [], [], []

    def add_view(data, target):
        _pad(binary, 4, b"\0")
        buffer_views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": target})
        binary.extend(data)
        return len(buffer_views) - 1

    def add_accessor(view, component, count, kind, minimum=None, maximum=None):
        accessor = {"bufferView": view, "componentType": component, "count": count, "type": kind}
        if minimum is not None:
            accessor["min"] = minimum
            accessor["max"] = maximum
        accessors.append(accessor)
        return len(accessors) - 1

    for part in parts:
        positions = [z_up_to_y_up(v) for v in part.vertices]
        normals = [z_up_to_y_up(v) for v in part.normals]
        flat_positions = [c for v in positions for c in v]
        flat_normals = [c for v in normals for c in v]
        # min/max는 float32로 저장한 값과 정확히 같아야 하므로 한 번 변환해서 구한다
        stored = struct.unpack("<{}f".format(len(flat_positions)), bytes(_floats(flat_positions)))
        minimum = [min(stored[k::3]) for k in range(3)]
        maximum = [max(stored[k::3]) for k in range(3)]

        position = add_accessor(add_view(_floats(flat_positions), ARRAY_BUFFER), FLOAT, len(positions), "VEC3",
                                minimum, maximum)
        normal = add_accessor(add_view(_floats(flat_normals), ARRAY_BUFFER), FLOAT, len(normals), "VEC3")

        flat_indices = [i for t in part.triangles for i in t]
        if len(positions) < 65536:
            component, data = UNSIGNED_SHORT, _pack("H", flat_indices)
        else:
            component, data = UNSIGNED_INT, _pack("I", flat_indices)
        indices = add_accessor(add_view(data, ELEMENT_ARRAY_BUFFER), component, len(flat_indices), "SCALAR")

        material = {
            "name": part.name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [srgb_to_linear(c) for c in part.color] + [part.opacity],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.45,
            },
        }
        if part.opacity < 1.0:
            material["alphaMode"] = "BLEND"
            material["doubleSided"] = True
        materials.append(material)
        primitives.append({"attributes": {"POSITION": position, "NORMAL": normal},
                           "indices": indices, "material": len(materials) - 1, "mode": TRIANGLES})

    _pad(binary, 4, b"\0")
    document = {
        "asset": {"version": "2.0", "generator": generator},
        "scene": 0,
        "scenes": [{"name": name, "nodes": [0]}],
        "nodes": [{"name": name, "mesh": 0}],
        "meshes": [{"name": name, "primitives": primitives}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(binary)}],
    }
    text = bytearray(json.dumps(document, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    _pad(text, 4, b" ")

    total = 12 + 8 + len(text) + 8 + len(binary)
    out = bytearray(struct.pack("<III", GLB_MAGIC, 2, total))
    out.extend(struct.pack("<II", len(text), CHUNK_JSON))
    out.extend(text)
    out.extend(struct.pack("<II", len(binary), CHUNK_BIN))
    out.extend(binary)
    return out


def write_glb(parts, path, name="fourd"):
    data = glb_bytes(parts, name)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def read_glb(data):
    """GLB 내용 -> (JSON dict, 바이너리 청크). 테스트와 확인용."""
    data = bytearray(data)
    magic, version, total = struct.unpack("<III", bytes(data[:12]))
    if magic != GLB_MAGIC or version != 2 or total != len(data):
        raise ValueError("Not a glTF 2.0 binary file.")
    json_length, json_type = struct.unpack("<II", bytes(data[12:20]))
    if json_type != CHUNK_JSON:
        raise ValueError("The first GLB chunk must be JSON.")
    document = json.loads(bytes(data[20:20 + json_length]).decode("utf-8"))
    offset = 20 + json_length
    binary = bytearray()
    if offset < len(data):
        bin_length, bin_type = struct.unpack("<II", bytes(data[offset:offset + 8]))
        if bin_type != CHUNK_BIN:
            raise ValueError("The second GLB chunk must be BIN.")
        binary = data[offset + 8:offset + 8 + bin_length]
    return document, binary
