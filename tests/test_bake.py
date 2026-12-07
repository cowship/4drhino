"""
조형물(bake, GLB/FBX 내보내기) 테스트.

Rhino 문서(레이어, 재질, 객체, 그룹)를 흉내 낸 가짜 테이블을 test_rhino_app의 가짜 Rhino 환경에
덧붙여 baker.py / bake.py / 패널 버튼의 흐름을 검증한다. 실제 메시와 FBX 파일은 Rhino 7에서 확인해야 한다.
"""
import os
import sys
import types

import pytest

from fourd import gltf
from tests.test_rhino_app import rhino, run_main  # noqa: F401  (rhino는 fixture)


# ---------------------------------------------------------------- 가짜 Rhino 문서

class FakeMesh(object):
    def __init__(self):
        self.Vertices = types.SimpleNamespace(items=[])
        self.Vertices.Add = lambda x, y, z: self.Vertices.items.append((x, y, z))
        self.Normals = types.SimpleNamespace(items=[])
        self.Normals.Add = lambda x, y, z: self.Normals.items.append((x, y, z))
        self.Faces = types.SimpleNamespace(items=[])
        self.Faces.AddFace = lambda a, b, c: self.Faces.items.append((a, b, c))
        self.compacted = False

    def Compact(self):
        self.compacted = True


class FakeLayer(object):
    def __init__(self):
        self.Name = None
        self.ParentLayerId = None
        self.Id = None
        self.FullPath = None


class FakeLayers(object):
    def __init__(self):
        self.items = []
        self.deleted = []

    def FindByFullPath(self, path, missing):
        for i, layer in enumerate(self.items):
            if layer.FullPath == path and i not in self.deleted:
                return i
        return missing

    def Add(self, layer):
        parent = [l for l in self.items if l.Id == layer.ParentLayerId] if layer.ParentLayerId else []
        layer.FullPath = parent[0].FullPath + "::" + layer.Name if parent else layer.Name
        layer.Id = "layer-{}".format(len(self.items))
        self.items.append(layer)
        return len(self.items) - 1

    def __getitem__(self, index):
        return self.items[index]

    def Delete(self, index, quiet):
        self.deleted.append(index)
        return True


class FakeMaterials(object):
    def __init__(self):
        self.items = []

    def Find(self, name, ignore_deleted):
        for i, m in enumerate(self.items):
            if m.Name == name:
                return i
        return -1

    def Add(self, material):
        self.items.append(material)
        return len(self.items) - 1


class FakeObjects(object):
    def __init__(self):
        self.items = {}
        self.selected = set()
        self.deleted = []

    def AddMesh(self, mesh, attributes):
        object_id = "obj-{}".format(len(self.items) + len(self.deleted))
        self.items[object_id] = (mesh, attributes)
        return object_id

    def Delete(self, object_id, quiet):
        self.items.pop(object_id)
        self.deleted.append(object_id)
        self.selected.discard(object_id)
        return True

    def UnselectAll(self):
        self.selected.clear()

    def Select(self, object_id):
        self.selected.add(object_id)

    def GetSelectedObjects(self, include_lights, include_grips):
        return [types.SimpleNamespace(Id=i) for i in sorted(self.selected)]


@pytest.fixture
def doc(rhino, monkeypatch):
    # 앞선 테스트가 import한 rhino_app 모듈은 그때의 가짜 scriptcontext를 붙잡고 있으므로 새로 import하게 한다
    # (패키지 속성으로 남은 하위 모듈도 'from rhino_app import x'에 다시 쓰이므로 패키지째 지운다)
    for name in list(sys.modules):
        if name == "rhino_app" or name.startswith("rhino_app."):
            monkeypatch.delitem(sys.modules, name)
    rhino_mod = sys.modules["Rhino"]
    rhino_mod.Geometry.Mesh = FakeMesh
    rhino_mod.DocObjects = types.SimpleNamespace(
        Layer=FakeLayer,
        Material=type("FakeMaterial", (object,), {"MaxShine": 255.0}),
        ObjectAttributes=lambda: types.SimpleNamespace(),
        ObjectColorSource=types.SimpleNamespace(ColorFromObject="color-from-object"),
        ObjectMaterialSource=types.SimpleNamespace(MaterialFromObject="material-from-object"))
    rhino_mod.UnitSystem = types.SimpleNamespace(Meters="m", Millimeters="mm")
    rhino_mod.RhinoMath = types.SimpleNamespace(
        UnitScale=lambda a, b: {("m", "mm"): 1000.0, ("m", "m"): 1.0}[(a, b)])
    sys.modules["System"].Guid = types.SimpleNamespace(Empty="empty-guid")

    sc = sys.modules["scriptcontext"].doc
    state = types.SimpleNamespace(undo=[], exports=[], groups=[], export_ok=True)
    sc.Layers = FakeLayers()
    sc.Materials = FakeMaterials()
    sc.Objects = FakeObjects()
    sc.Groups = types.SimpleNamespace(Add=lambda name, ids: state.groups.append((name, list(ids))))
    sc.ModelUnitSystem = "mm"
    sc.Views.RedrawEnabled = True

    def begin(name):
        state.undo.append(("begin", name))
        return 7

    def end(record):
        state.undo.append(("end", record))

    def export_selected(path):
        # 내보내는 순간 선택된 객체를 기록하고 빈 파일을 만든다
        state.exports.append((path, [sc.Objects.items[i] for i in sorted(sc.Objects.selected)]))
        if state.export_ok:
            open(path, "w").close()
        return state.export_ok

    sc.BeginUndoRecord = begin
    sc.EndUndoRecord = end
    sc.ExportSelected = export_selected
    state.doc = sc
    return state


def _scene(overrides=None):
    from rhino_app import scene_config
    config = scene_config.merged_config(overrides)
    return scene_config.build_scene(config), config


# ---------------------------------------------------------------- sculpture (순수 Python)

def test_build_parts_sizes_follow_the_shape():
    from rhino_app import sculpture
    scene, config = _scene()
    parts = sculpture.build_parts(scene, 0.5, config)
    edges = [p for p in parts if p.name.startswith("edges")]
    joints = [p for p in parts if p.name.startswith("joints")]
    assert edges and joints
    # 테서랙트: 외접 반지름 2 x 배율 10 = 20, 꼭짓점 구 반지름 = 0.06 x 20
    lower, upper = joints[0].bounds()
    assert max(upper[k] - lower[k] for k in range(3)) >= 2 * 1.2 - 1e-9
    assert not any(p.name.startswith("solid") for p in parts)


def test_build_parts_section_adds_solid_for_convex_shapes():
    from rhino_app import sculpture
    scene, config = _scene({"display": "section", "section_offset": 0.2})
    parts = sculpture.build_parts(scene, 0.5, config)
    solids = [p for p in parts if p.name.startswith("solid")]
    assert len(solids) == 1 and solids[0].opacity == pytest.approx(0.35)
    no_solid = sculpture.build_parts(scene, 0.5, dict(config, bake_solid=False))
    assert not any(p.name.startswith("solid") for p in no_solid)


def test_build_parts_errors():
    from rhino_app import sculpture
    scene, config = _scene({"display": "section", "section_offset": 1.0})
    scene.set_section(scene.radius * 5)     # 도형 밖
    with pytest.raises(ValueError):
        sculpture.build_parts(scene, 0.5, config)
    scene, config = _scene()
    with pytest.raises(ValueError):
        sculpture.build_parts(scene, 0.5, dict(config, bake_tube_radius=0))
    with pytest.raises(TypeError):
        sculpture.build_parts(scene, 0.5, dict(config, bake_segments="12"))


def test_export_parts_fit_size_in_meters():
    from fourd.mesh import parts_bounds
    from rhino_app import sculpture
    scene, config = _scene({"export_size": 1.5})
    parts = sculpture.export_parts(sculpture.build_parts(scene, 0.5, config), config)
    lower, upper = parts_bounds(parts)
    assert max(upper[k] - lower[k] for k in range(3)) == pytest.approx(1.5)
    assert lower[2] == pytest.approx(0.0)


def test_export_path(tmp_path):
    from rhino_app import sculpture
    _, config = _scene({"export_folder": str(tmp_path / "out")})
    path = sculpture.export_path(config, "24-cell", "section", "glb", now=0)
    assert os.path.dirname(path) == str(tmp_path / "out") and os.path.isdir(os.path.dirname(path))
    assert os.path.basename(path).startswith("24-cell_section_") and path.endswith(".glb")
    with pytest.raises(ValueError):
        sculpture.export_path(config, "24-cell", "section", "obj")


def test_relative_export_folder_is_inside_the_repo():
    from rhino_app import scene_config, sculpture
    _, config = _scene()
    assert sculpture.export_folder(config) == os.path.join(scene_config.REPO_ROOT, "exports")


# ---------------------------------------------------------------- baker (가짜 Rhino)

def test_bake_adds_grouped_meshes_on_new_layer(doc):
    from rhino_app import baker, sculpture
    scene, config = _scene()
    layer, ids = baker.bake(scene, 0.5, config, "tesseract")
    parts = sculpture.build_parts(scene, 0.5, config)

    assert layer.startswith("4D Bake::tesseract_projection_")
    assert len(ids) == len(parts)
    assert doc.undo == [("begin", "4D bake"), ("end", 7)]
    assert doc.groups and sorted(doc.groups[0][1]) == sorted(ids)
    mesh, attributes = doc.doc.Objects.items[ids[0]]
    assert mesh.compacted
    assert len(mesh.Vertices.items) == len(parts[0].vertices)
    assert len(mesh.Faces.items) == len(parts[0].triangles)
    assert attributes.ObjectColor == parts[0].color
    assert doc.doc.Materials.items[attributes.MaterialIndex].DiffuseColor == parts[0].color

    # 두 번째 bake: 새 하위 레이어, 같은 색의 재질은 다시 쓴다
    materials = len(doc.doc.Materials.items)
    layer2, _ = baker.bake(scene, 0.5, config, "tesseract")
    assert layer2 != layer and layer2.startswith("4D Bake::")
    assert len(doc.doc.Materials.items) == materials


def test_export_glb_writes_meter_sized_file(doc, tmp_path):
    from rhino_app import baker
    scene, config = _scene({"export_folder": str(tmp_path)})
    path = baker.export_glb(scene, 0.5, config, "tesseract")
    document, _ = gltf.read_glb(open(path, "rb").read())
    accessors = [document["accessors"][p["attributes"]["POSITION"]] for p in document["meshes"][0]["primitives"]]
    lower = [min(a["min"][k] for a in accessors) for k in range(3)]
    upper = [max(a["max"][k] for a in accessors) for k in range(3)]
    assert max(upper[k] - lower[k] for k in range(3)) == pytest.approx(1.0, abs=1e-6)
    assert lower[1] == pytest.approx(0.0, abs=1e-6)       # Y-up 바닥
    assert not doc.doc.Objects.items                      # 문서는 건드리지 않는다


def test_export_fbx_uses_temporary_objects_in_document_units(doc, tmp_path):
    from rhino_app import baker
    doc.doc.Objects.Select("user-object")
    scene, config = _scene({"export_folder": str(tmp_path)})
    path = baker.export_fbx(scene, 0.5, config, "tesseract")

    assert os.path.isfile(path) and path.endswith(".fbx")
    exported_path, objects = doc.exports[0]
    assert exported_path == path and objects
    # 1 m = 1000 mm 문서 단위
    xs = [v[0] for mesh, _ in objects for v in mesh.Vertices.items]
    zs = [v[2] for mesh, _ in objects for v in mesh.Vertices.items]
    assert max(max(xs) - min(xs), max(zs) - min(zs)) <= 1000.0 + 1e-6
    assert max(zs) - min(zs) > 100
    # 임시 객체와 레이어는 지우고, 사용자의 선택은 되돌린다
    assert not doc.doc.Objects.items
    assert doc.doc.Layers.deleted
    assert doc.doc.Objects.selected == {"user-object"}
    assert doc.doc.Views.RedrawEnabled


def test_export_fbx_failure_still_cleans_up(doc, tmp_path):
    from rhino_app import baker
    doc.export_ok = False
    scene, config = _scene({"export_folder": str(tmp_path)})
    with pytest.raises(RuntimeError):
        baker.export_fbx(scene, 0.5, config, "tesseract")
    assert not doc.doc.Objects.items


# ---------------------------------------------------------------- 패널 버튼, bake.py

def _button(panel, text):
    for row in panel.form.Content.rows:
        for control in row:
            if getattr(control, "Text", None) == text:
                return control
    raise AssertionError("no button {!r}".format(text))


def test_panel_sculpture_buttons(doc, tmp_path, capsys):
    run_main({"export_folder": str(tmp_path), "shape": "16-cell"})
    panel = sys.modules["scriptcontext"].sticky["fourd.panel"]

    bake = _button(panel, "Bake to Rhino")
    bake.Click.fire(bake, None)
    assert panel.status_label.Text.startswith("baked ")
    assert "4D Bake::16-cell_projection_" in panel.status_label.Text

    glb = _button(panel, "Export GLB")
    glb.Click.fire(glb, None)
    saved = panel.status_label.Text
    assert saved.startswith("saved ") and saved.endswith(".glb")
    assert os.path.isfile(saved[len("saved "):])

    fbx = _button(panel, "Export FBX")
    doc.export_ok = False
    fbx.Click.fire(fbx, None)
    assert panel.status_label.Text.startswith("failed: ")
    # 실패해도 다음 시도는 된다
    doc.export_ok = True
    fbx.Click.fire(fbx, None)
    assert panel.status_label.Text.endswith(".fbx")
    out = capsys.readouterr().out
    assert out.count("fourd: failed") == 1 and out.count("fourd: saved") == 2


def test_bake_script_uses_running_scene(doc, tmp_path):
    run_main({"export_folder": str(tmp_path), "shape": "5-cell"})
    animator = sys.modules["scriptcontext"].sticky["fourd.animator"]
    animator.t = 1.25
    bake_script = __import__("rhino_app.bake", fromlist=["main"])
    scene, t, config, shape = bake_script.current_scene()
    assert scene is animator.scene and t == 1.25 and shape == "5-cell"
    bake_script.main()
    files = sorted(os.listdir(str(tmp_path)))
    assert [f.rsplit(".", 1)[1] for f in files] == ["fbx", "glb"]
    assert all(f.startswith("5-cell_projection_") for f in files)


def test_bake_script_without_running_scene(doc):
    bake_script = __import__("rhino_app.bake", fromlist=["main"])
    scene, t, config, shape = bake_script.current_scene()
    assert shape == "tesseract" and t == config["start_time"]
    assert len(scene.frame(t).lines) == 32
