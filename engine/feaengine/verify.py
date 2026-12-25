"""답을 아는 문제 7개. 코드를 고칠 때마다 실행한다: python -m feaengine verify"""
import tempfile
import numpy as np
import gmsh
from . import assemble, ccx, loads, mesh, solve, stress
from .materials import elasticity

AL = {"E": 68900., "nu": 0.33, "rho": 2.7e-9}


def _box(l, b, h, size):
    with mesh.session():
        gmsh.model.occ.addBox(0, 0, 0, l, b, h)
        gmsh.model.occ.synchronize()
        return mesh.volume_mesh(l * b * h, 1, 10**7, size)


def _face(m, axis, value):
    """좌표축에 수직인 평면 위의 면 번호"""
    return [t for t, f in m.faces.items() if np.allclose(m.xyz[f][..., axis], value, atol=1e-6)]


def patch():
    """모든 곳의 변형률이 같으면 응력도 정확히 같아야 한다"""
    m = _box(10, 8, 6, 3)
    D = elasticity(210000, .3)
    grad = np.array([[1, .4, .2], [.3, -.5, .6], [.1, .2, .7]]) * 1e-3
    exact = (m.xyz @ grad.T).ravel()
    edge = np.zeros(len(m.xyz), bool)
    for k, w in enumerate((10, 8, 6)):
        edge |= np.isclose(m.xyz[:, k], 0) | np.isclose(m.xyz[:, k], w)
    bd = (3 * np.where(edge)[0][:, None] + np.arange(3)).ravel()
    inner = np.setdiff1d(np.arange(m.dof), bd)
    K = assemble.stiffness(m.xyz, m.conn, D)
    u = exact.copy()
    u[inner] = solve._direct(K[inner][:, inner].tocsr(), -(K[inner][:, bd] @ exact[bd]))
    S, _ = stress.nodal_stress(m.xyz, m.conn, D, u)
    g = grad + grad.T
    want = D @ np.array([grad[0, 0], grad[1, 1], grad[2, 2], g[0, 1], g[1, 2], g[2, 0]])
    return 0.0, float(np.abs(S - want).max() / np.abs(want).max()), 1e-10, "상대 오차"


def _beam():
    m = _box(100, 10, 10, 2.5)
    fixed = loads.build_fixed(m, [{"faces": _face(m, 0, 0)}])
    return m, elasticity(AL["E"], AL["nu"]), fixed


def beam_tip():
    """외팔보 끝 처짐 = 굽힘 PL^3/3EI + 전단"""
    m, D, fixed = _beam()
    F = loads.build_forces(m, [{"type": "force", "faces": _face(m, 0, 100), "newton": [0, 0, -100]}], 0)
    u, _ = solve.static(assemble.stiffness(m.xyz, m.conn, D), F, fixed, m.xyz)
    G, ks, I = AL["E"] / 2 / (1 + AL["nu"]), 10 * (1 + AL["nu"]) / (12 + 11 * AL["nu"]), 1e4 / 12
    return (100 * 100**3 / (3 * AL["E"] * I) + 100 * 100 / (ks * G * 100),
            float(-u[2::3][np.isclose(m.xyz[:, 0], 100)].mean()), .02, "mm")


def beam_frequency():
    """외팔보 1차 진동수 (오일러 보 이론)"""
    m, D, fixed = _beam()
    f, _ = solve.modal(assemble.stiffness(m.xyz, m.conn, D), assemble.mass(m.xyz, m.conn, AL["rho"]), fixed, 2)
    return (float(1.875104**2 / 2 / np.pi * np.sqrt(AL["E"] * 1e4 / 12 / (AL["rho"] * 100 * 100**4))),
            float(f[0]), .01, "Hz")


def _quarter(build, size, bg=None):
    with mesh.session():
        build(gmsh.model.occ)
        gmsh.model.occ.synchronize()
        if bg:
            f = gmsh.model.mesh.field
            f.add("MathEval", 1); f.setString(1, "F", bg); f.setAsBackgroundMesh(1)
            gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
        return mesh.volume_mesh(1, 1, 10**7, size)


def plate_hole():
    """구멍 뚫린 판의 응력집중 (Howland 식, 폭 100, 구멍 20)"""
    def shape(o):
        o.addBox(0, 0, 0, 100, 50, 1); o.addCylinder(0, 0, 0, 0, 0, 1, 10); o.cut([(3, 1)], [(3, 2)])
    m = _quarter(shape, 8, "Max(0.7,0.15*(Sqrt(x*x+y*y)-10)+0.7)")
    D = elasticity(210000, .3)
    fixed = loads.build_fixed(m, [{"faces": _face(m, k, 0), "dirs": d} for k, d in enumerate("xyz")])
    F = loads.build_forces(m, [{"type": "pressure", "faces": _face(m, 0, 100), "mpa": -100}], 0)
    u, _ = solve.static(assemble.stiffness(m.xyz, m.conn, D), F, fixed, m.xyz)
    S, _ = stress.nodal_stress(m.xyz, m.conn, D, u)
    top = np.isclose(m.xyz[:, 0], 0, atol=1e-6) & np.isclose(m.xyz[:, 1], 10, atol=1e-3)
    r = .2
    return (3 - 3.14 * r + 3.667 * r**2 - 1.527 * r**3) / (1 - r), float(S[top, 0].mean() / 100), .03, "배"


def thick_cylinder():
    """두꺼운 원통에 내압 10 MPa, 안쪽 벽의 둘레 응력 (Lame 식)"""
    def shape(o):
        o.addCylinder(0, 0, 0, 0, 0, 5, 40, 1, np.pi / 2); o.addCylinder(0, 0, 0, 0, 0, 5, 20, 2, np.pi / 2)
        o.cut([(3, 1)], [(3, 2)])
    m = _quarter(shape, 2)
    D = elasticity(210000, .3)
    fixed = loads.build_fixed(m, [{"faces": _face(m, 0, 0), "dirs": "x"}, {"faces": _face(m, 1, 0), "dirs": "y"},
                                  {"faces": _face(m, 2, 0) + _face(m, 2, 5), "dirs": "z"}])
    inner = [t for t, f in m.faces.items()
             if np.allclose(np.hypot(*m.xyz[f[:, :3]].reshape(-1, 3)[:, :2].T), 20, atol=1e-6)]
    F = loads.build_forces(m, [{"type": "pressure", "faces": inner, "mpa": 10}], 0)
    u, _ = solve.static(assemble.stiffness(m.xyz, m.conn, D), F, fixed, m.xyz)
    S, _ = stress.nodal_stress(m.xyz, m.conn, D, u)
    p = np.isclose(m.xyz[:, 0], 0, atol=1e-6) & np.isclose(m.xyz[:, 1], 20, atol=1e-4)
    return 10 * (20**2 + 40**2) / (40**2 - 20**2), float(S[p, 0].mean()), .02, "MPa"


def nafems_le10():
    """NAFEMS LE10 두꺼운 판, D점의 yy 응력 -5.38 MPa"""
    def shape(o):
        a, b, q = o.addDisk(0, 0, 0, 3250, 2750), o.addDisk(0, 0, 0, 2000, 1000), o.addRectangle(0, 0, 0, 5000, 5000)
        r, _ = o.cut([(2, a)], [(2, b)])
        r, _ = o.intersect(r, [(2, q)])
        o.extrude([next(e for e in o.extrude(r, 0, 0, 300) if e[0] == 2)], 0, 0, 300)
        o.removeAllDuplicates()
    m = _quarter(shape, 100)
    D = elasticity(210000, .3)
    x, y, z = m.xyz.T
    outer = [t for t, f in m.faces.items() if np.allclose(
        (x[f[:, :3]] / 3250)**2 + (y[f[:, :3]] / 2750)**2, 1, atol=1e-4)]
    fixed = loads.build_fixed(m, [{"faces": _face(m, 1, 0), "dirs": "y"}, {"faces": _face(m, 0, 0), "dirs": "x"},
                                  {"faces": outer, "dirs": "xy"}])
    rim = np.unique(np.concatenate([m.faces[t].ravel() for t in outer]))
    fixed = np.union1d(fixed, 3 * rim[np.isclose(z[rim], 300, atol=1e-4)] + 2)
    F = loads.build_forces(m, [{"type": "pressure", "faces": _face(m, 2, 600), "mpa": 1}], 0)
    u, _ = solve.static(assemble.stiffness(m.xyz, m.conn, D), F, fixed, m.xyz)
    S, _ = stress.nodal_stress(m.xyz, m.conn, D, u)
    i = np.argmin((x - 2000)**2 + y**2 + (z - 600)**2)
    return -5.38, float(S[i, 1]), .03, "MPa"


def calculix():
    """같은 메시를 CalculiX로 풀어 변위 비교"""
    m, D, fixed = _beam()
    F = loads.build_forces(m, [{"type": "force", "faces": _face(m, 0, 100), "newton": [0, 0, -100]}], 0)
    u, _ = solve.static(assemble.stiffness(m.xyz, m.conn, D), F, fixed, m.xyz)
    with tempfile.TemporaryDirectory() as wd:
        return 0.0, ccx.cross_check(wd, m, AL, F, fixed, u), 1e-5, "상대 차이"


PROBLEMS = {"패치 시험": patch, "외팔보 처짐": beam_tip, "구멍 판 응력집중": plate_hole,
            "두꺼운 원통 내압": thick_cylinder, "외팔보 진동수": beam_frequency,
            "NAFEMS LE10": nafems_le10, "CalculiX 비교": calculix}


def judge(want, got, tol):
    return abs(got - want) <= (tol * abs(want) if want else tol)


def main():
    failed = 0
    for name, fn in PROBLEMS.items():
        if fn is calculix and not ccx.find():
            print(f"건너뜀  {name}: CalculiX가 설치되어 있지 않음")
            continue
        want, got, tol, unit = fn()
        ok = judge(want, got, tol)
        failed += not ok
        diff = f"{got / want - 1:+.2%}" if want else ""
        print(f"{'통과' if ok else '실패'}    {name}: 기준 {want:.6g}, 계산 {got:.6g} {unit} {diff}")
    print("모두 통과했습니다." if not failed else f"{failed}개 실패")
    return failed
