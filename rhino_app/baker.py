# -*- coding: utf-8 -*-
"""
조형물 bake와 내보내기 (Rhino 7).

  - bake:       현재 프레임을 실제 Rhino 메시 객체로 문서에 넣는다.
                "4D Bake" 레이어 아래 bake마다 새 하위 레이어, 색마다 메시 하나와 재질 하나, 한 그룹.
                Undo 한 번으로 되돌릴 수 있다. 문서에 남으므로 저장, 편집, 다른 형식 내보내기가 가능하다
  - export_glb: GLB 파일 (fourd.gltf, Rhino 없이 직접 쓴다). Y-up, 미터.
                Meta Quest 브라우저의 WebXR 뷰어, Blender, Unity(glTFast)에서 열린다

내보내는 파일은 가장 긴 변이 export_size 미터, 가운데가 원점, 바닥이 높이 0이다.
"""
from __future__ import print_function

import os

import Rhino
import scriptcontext as sc
import System.Drawing

from fourd import gltf
from rhino_app import sculpture

ROOT_LAYER = "4D Bake"


def _color(c):
    return System.Drawing.Color.FromArgb(c[0], c[1], c[2])


def to_rhino_mesh(part):
    mesh = Rhino.Geometry.Mesh()
    for x, y, z in part.vertices:
        mesh.Vertices.Add(x, y, z)
    for x, y, z in part.normals:
        mesh.Normals.Add(x, y, z)
    for a, b, c in part.triangles:
        mesh.Faces.AddFace(a, b, c)
    mesh.Compact()
    return mesh


def _layer(full_name, parent=None):
    # 이름(전체 경로)으로 레이어를 찾고, 없으면 만든다. 레이어 인덱스 반환
    index = sc.doc.Layers.FindByFullPath(full_name, -1)
    if index >= 0:
        return index
    layer = Rhino.DocObjects.Layer()
    layer.Name = full_name.split("::")[-1]
    if parent is not None:
        layer.ParentLayerId = sc.doc.Layers[parent].Id
    return sc.doc.Layers.Add(layer)


def _new_sublayer(parent_name, base):
    parent = _layer(parent_name)
    name, k = base, 2
    while sc.doc.Layers.FindByFullPath("{}::{}".format(parent_name, name), -1) >= 0:
        name = "{} ({})".format(base, k)
        k += 1
    return _layer("{}::{}".format(parent_name, name), parent)


def _material(part):
    # 같은 색/불투명도의 재질은 다시 만들지 않고 쓴다
    name = "4D {}-{}-{} {:.2f}".format(part.color[0], part.color[1], part.color[2], part.opacity)
    index = sc.doc.Materials.Find(name, True)
    if index >= 0:
        return index
    material = Rhino.DocObjects.Material()
    material.Name = name
    material.DiffuseColor = _color(part.color)
    material.Transparency = 1.0 - part.opacity
    material.Shine = 0.3 * Rhino.DocObjects.Material.MaxShine
    return sc.doc.Materials.Add(material)


def add_parts(parts, layer_index, group_name=None):
    """MeshPart 목록 -> 문서의 메시 객체들. 객체 id 목록 반환"""
    ids = []
    for part in parts:
        if not part.triangles:
            continue
        attributes = Rhino.DocObjects.ObjectAttributes()
        attributes.Name = part.name
        attributes.LayerIndex = layer_index
        attributes.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        attributes.ObjectColor = _color(part.color)
        attributes.MaterialSource = Rhino.DocObjects.ObjectMaterialSource.MaterialFromObject
        attributes.MaterialIndex = _material(part)
        object_id = sc.doc.Objects.AddMesh(to_rhino_mesh(part), attributes)
        if object_id != System.Guid.Empty:
            ids.append(object_id)
    if group_name and len(ids) > 1:
        sc.doc.Groups.Add(group_name, _guid_list(ids))
    return ids


def _guid_list(ids):
    # .NET 메서드에 넘길 List<Guid>
    try:
        from System.Collections.Generic import List
        return List[System.Guid](ids)
    except ImportError:
        return ids


# ---------------------------------------------------------------- 명령


def bake(scene, t, config, shape):
    """현재 프레임을 문서에 넣는다. (레이어 이름, 객체 id 목록) 반환"""
    parts = sculpture.build_parts(scene, t, config)
    name = sculpture.base_name(shape, scene.display)
    record = sc.doc.BeginUndoRecord("4D bake")
    try:
        layer = _new_sublayer(ROOT_LAYER, name)
        ids = add_parts(parts, layer, name)
    finally:
        sc.doc.EndUndoRecord(record)
    sc.doc.Views.Redraw()
    return sc.doc.Layers[layer].FullPath, ids


def export_glb(scene, t, config, shape, path=None):
    parts = sculpture.export_parts(sculpture.build_parts(scene, t, config), config)
    path = path or sculpture.export_path(config, shape, scene.display, "glb")
    gltf.write_glb(parts, path, name=os.path.splitext(os.path.basename(path))[0])
    return path
