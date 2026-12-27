"""하중 변환, 고정 검사, 풀이 방법, 파일 읽기"""
import shutil
from pathlib import Path
import numpy as np
import pytest
import gmsh
from feaengine import FeaError, analysis, assemble, binfile, ccx, loads, mesh, solve, verify
from feaengine.materials import elasticity, resolve

BRACKET = Path(__file__).parent.parent / "examples" / "bracket.step"
SPEC = {"analysis": "static", "material": "al6061-t6", "mesh": {"size_mm": 5}, "verify": False,
        "fixed": [{"faces": [6, 7]}], "loads": [{"type": "force", "faces": [12], "newton": [0, 0, -150]}]}


@pytest.fixture(scope="module")
def box():
    return verify._box(20, 10, 10, 4)


def total(F):
    return F.reshape(-1, 3).sum(0)


def test_force_total(box):
    F = loads.build_forces(box, [{"type": "force", "faces": verify._face(box, 0, 20), "newton": [3, -4, 5]}], 0)
    assert np.allclose(total(F), [3, -4, 5])


def test_pressure_pushes_into_part(box):
    F = loads.build_forces(box, [{"type": "pressure", "faces": verify._face(box, 2, 10), "mpa": 2}], 0)
    assert np.allclose(total(F), [0, 0, -400])                          # 2 MPa x 200 mm2, 아래로
    F = loads.build_forces(box, [{"type": "pressure", "faces": list(box.faces), "mpa": 2}], 0)
    assert np.allclose(total(F), 0, atol=1e-9)                          # 사방에서 누르면 합이 0


def test_gravity_equals_weight(box):
    F = loads.build_forces(box, [{"type": "gravity", "g": [0, 0, -1]}], 2.7e-9)
    assert total(F)[2] == pytest.approx(-2000 * 2.7e-9 * 9806.65)       # 부피 2000 mm3


def test_mass_matrix(box):
    M = assemble.mass(box.xyz, box.conn, 2.7e-9)
    assert M.sum() / 3 == pytest.approx(2000 * 2.7e-9)


def test_free_motions(box):
    def left(fixed):
        return solve.free_motions(box.xyz, loads.build_fixed(box, fixed))
    x0, y0, z0 = (verify._face(box, k, 0) for k in range(3))
    assert left([]) == 6
    assert left([{"faces": x0}]) == 0
    assert left([{"faces": z0, "dirs": "z"}]) == 3                      # 바닥에서 미끄러지고 돌 수 있음
    assert left([{"faces": x0, "dirs": "x"}, {"faces": y0, "dirs": "y"}, {"faces": z0, "dirs": "z"}]) == 0


def test_iterative_matches_direct(box):
    K = assemble.stiffness(box.xyz, box.conn, elasticity(68900, .33))
    fixed = loads.build_fixed(box, [{"faces": verify._face(box, 0, 0)}])
    F = loads.build_forces(box, [{"type": "force", "faces": verify._face(box, 0, 20), "newton": [1, 2, 3]}], 0)
    a, how_a = solve.static(K, F, fixed, box.xyz, "direct")
    b, how_b = solve.static(K, F, fixed, box.xyz, "iterative")
    assert "직접법" in how_a and "반복법" in how_b
    assert np.allclose(a, b, atol=1e-6 * np.abs(a).max())


def test_free_beam_frequency():
    """양 끝이 자유로운 보. 강체 운동 6개는 빠지고 첫 굽힘 진동수부터 나온다."""
    m = verify._box(200, 10, 10, 4)
    al = verify.AL
    f, _ = solve.modal(assemble.stiffness(m.xyz, m.conn, elasticity(al["E"], al["nu"])),
                       assemble.mass(m.xyz, m.conn, al["rho"]), np.zeros(0, int), 2)
    theory = 4.730041**2 / 2 / np.pi * np.sqrt(al["E"] * 1e4 / 12 / (al["rho"] * 100 * 200**4))
    assert f[0] == pytest.approx(theory, rel=.02)


def test_korean_path(tmp_path):
    src = tmp_path / "내 부품 폴더"
    src.mkdir()
    shutil.copy(BRACKET, src / "브래킷 1호.step")
    f = mesh.import_copy(src / "브래킷 1호.step", tmp_path / "w")
    s, raw = analysis.run(f, SPEC, tmp_path)
    assert s["checks"][0]["level"] == "ok" and s["reaction_n"][2] == pytest.approx(150)
    a, _ = binfile.unpack(raw)
    assert a["disp"].shape == a["xyz"].shape and a["tris"].max() == len(a["xyz"]) - 1
    assert len(a["tris"]) == len(a["tri_face"])


def test_stl_gives_same_answer(tmp_path):
    with mesh.session():
        gmsh.model.occ.addBox(0, 0, 0, 40, 10, 10); gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMax", 5); gmsh.model.mesh.generate(2)
        gmsh.write(str(tmp_path / "bar.stl"))
    with mesh.session():
        mesh.load_shape(tmp_path / "bar.stl")
        p = mesh.preview()
    assert len(p["faces"]) == 6 and p["volume"] == pytest.approx(4000)
    ends = {round(f["center"][0]): f["id"] for f in p["faces"] if abs(f["area"] - 100) < 1}
    s, _ = analysis.run(tmp_path / "bar.stl", dict(
        SPEC, mesh={"size_mm": 4}, fixed=[{"faces": [ends[0]]}],
        loads=[{"type": "force", "faces": [ends[40]], "newton": [1000, 0, 0]}]), tmp_path)
    assert s["max_disp_mm"] == pytest.approx(1000 * 40 / (68900 * 100), rel=.03)    # PL/EA


def test_open_stl_is_refused():
    t = np.random.default_rng(0).random((5, 3, 3))
    with pytest.raises(FeaError, match="닫혀 있지 않습니다"):
        mesh.check_watertight(t)


@pytest.mark.parametrize("change, message", [
    ({"fixed": []}, "고정이 부족"),
    ({"loads": []}, "하중을 하나 이상"),
    ({"loads": [{"type": "force", "faces": [99], "newton": [0, 0, 1]}]}, "모델에 없습니다"),
    ({"loads": [{"type": "force", "faces": [6], "newton": [0, 0, 0]}]}, "하중이 0"),
    ({"material": "없는재료"}, "찾을 수 없습니다"),
    ({"material": {"E": 70000, "nu": 0.5, "rho": 2.7}}, "범위"),
    ({"mesh": {"size_mm": 5, "max_dof": 1000}}, "상한"),
])
def test_errors_are_clear(tmp_path, change, message):
    f = mesh.import_copy(BRACKET, tmp_path)
    with pytest.raises(FeaError, match=message):
        analysis.run(f, {**SPEC, **change}, tmp_path)


def test_warnings(tmp_path):
    f = mesh.import_copy(BRACKET, tmp_path)
    heavy = {**SPEC, "loads": [{"type": "force", "faces": [12], "newton": [0, 0, -5000]}]}
    s, _ = analysis.run(f, heavy, tmp_path)
    ids = {c["id"] for c in s["checks"] if c["level"] == "warn"}
    assert {"yield", "large", "near_fixed"} <= ids and s["safety"] < 1


def test_density_unit():
    assert resolve("al6061-t6")["rho"] == pytest.approx(2.7e-9)


@pytest.fixture(scope="module")
def holes(tmp_path_factory):
    """구멍이 많아 메시를 더 거칠게 만들 수 없는 판"""
    f = tmp_path_factory.mktemp("holes") / "model.step"
    with mesh.session():
        o = gmsh.model.occ
        o.addBox(0, 0, 0, 24, 24, 3)
        o.cut([(3, 1)], [(3, o.addCylinder(5 + 7 * i, 5 + 7 * j, 0, 0, 0, 3, 1.5)) for i in range(3) for j in range(3)])
        o.synchronize()
        gmsh.write(str(f))
    return f


def test_comparison_uses_really_different_meshes(holes):
    with mesh.session():
        mesh.load_shape(holes)
        v = mesh.preview()["volume"]
        m = mesh.volume_mesh(v, 6000)
        fine, rough = mesh.comparison_pair(m, v)
        assert fine.dof >= mesh.MIN_RATIO * rough.dof
        assert rough is m                                               # 거칠게 못 하니 더 촘촘한 쪽을 만들었다
        assert mesh.comparison_pair(m, v, limit=m.dof)[1] is None       # 그것도 못 하면 비교하지 않는다


def test_no_pass_without_comparison(holes, tmp_path, monkeypatch):
    monkeypatch.setattr(mesh, "comparison_pair", lambda m, *a: (m, None))
    with mesh.session():
        mesh.load_shape(holes)
        ends = {round(f["center"][0], 3): f["id"] for f in mesh.preview()["faces"]}
    s, _ = analysis.run(holes, {**SPEC, "verify": True, "mesh": {"size_mm": 3}, "fixed": [{"faces": [ends[0]]}],
                                "loads": [{"type": "force", "faces": [ends[24]], "newton": [0, 0, -1]}]}, tmp_path)
    level = {c["id"]: c["level"] for c in s["checks"]}
    assert level["conv_none"] == "warn" and "conv_vm" not in level and "convergence" not in s


def test_calculix_runs_on_one_thread(box, tmp_path, monkeypatch):
    seen = {}

    def fake(cmd, env, **kw):
        seen.update(env)
        raise FeaError("여기까지")
    monkeypatch.setattr(ccx, "find", lambda: "ccx")
    monkeypatch.setattr(ccx.subprocess, "run", fake)
    with pytest.raises(FeaError, match="여기까지"):
        ccx.cross_check(tmp_path, box, verify.AL, np.zeros(box.dof), np.zeros(0, int), np.zeros(box.dof))
    assert seen["OMP_NUM_THREADS"] == seen["NUMBER_OF_CPUS"] == "1"


@pytest.mark.parametrize("dirs, left", [("z", 3), ("xz", 1)])
def test_loose_part_has_no_fake_zero_frequency(tmp_path, dirs, left):
    """한두 방향만 고정하면 남는 강체 운동(0 Hz)을 빼고, 고정이 부족하다고 알려야 한다"""
    f = mesh.import_copy(BRACKET, tmp_path)
    with mesh.session():
        mesh.load_shape(f)
        base = [x["id"] for x in mesh.preview()["faces"] if abs(x["center"][2]) < 1e-6]
    s, _ = analysis.run(f, {**SPEC, "analysis": "modal", "fixed": [{"faces": base, "dirs": dirs}]}, tmp_path)
    level = {c["id"]: c for c in s["checks"]}
    assert min(s["frequencies_hz"]) > 100 and len(s["frequencies_hz"]) == 6
    assert level["residual"]["level"] == "ok"
    assert level["free"]["level"] == "warn" and f"{left}가지" in level["free"]["text"]


@pytest.mark.parametrize("bad", [-5, float("nan"), float("inf")])
def test_bad_strength_is_refused(bad):
    with pytest.raises(FeaError, match="강도"):
        resolve({"E": 2300, "nu": .35, "rho": 1.24, "yield": bad})
    assert resolve({"E": 2300, "nu": .35, "rho": 1.24, "yield": 0})["yield"] == 0


def test_calculix_uses_coarse_mesh_when_too_big(tmp_path, monkeypatch):
    f, seen = mesh.import_copy(BRACKET, tmp_path), []
    monkeypatch.setattr(ccx, "MAX_DOF", 15000)
    monkeypatch.setattr(ccx, "cross_check", lambda wd, m, *a: seen.append(m.dof) or 0.0)
    s, _ = analysis.run(f, {**SPEC, "verify": True, "ccx": True, "mesh": {"size_mm": 3}}, tmp_path)
    assert s["dof"] > 15000 and seen == [s["convergence"]["coarse_dof"]] == [s["ccx_dof"]]
    assert next(c for c in s["checks"] if c["id"] == "ccx")["text"].startswith("거친 메시")
