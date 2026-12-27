"""해석 한 건을 처음부터 끝까지 실행한다. 화면, 명령줄, 시험이 모두 이 함수를 쓴다."""
import time
from pathlib import Path
import numpy as np
from . import FeaError, assemble, binfile, ccx, loads, mesh as meshing, solve, stress
from .materials import elasticity, resolve

LEVELS = {"coarse": 50_000, "normal": 150_000, "fine": 400_000}


def _check(cid, ok, text, level=None):
    return {"id": cid, "level": level or ("ok" if ok else "warn"), "text": text}


def _surface(m):
    """겉면만 추린다: 2차 삼각형 하나를 작은 삼각형 4개로 나눠 휜 변형도 매끄럽게 보이게 한다"""
    t = np.vstack(list(m.faces.values()))
    owner = np.concatenate([np.full(len(f), k) for k, f in m.faces.items()])
    sub = t[:, [0, 3, 5, 3, 1, 4, 5, 4, 2, 3, 4, 5]].reshape(-1, 3)
    line = np.sort(t[:, [0, 3, 3, 1, 1, 4, 4, 2, 2, 5, 5, 0]].reshape(-1, 2), axis=1)
    used = np.unique(t)
    remap = -np.ones(len(m.xyz), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return used, remap[sub], np.repeat(owner, 4), remap[np.unique(line, axis=0)]


def _solve_static(m, mat, spec, progress=None):
    D = elasticity(mat["E"], mat["nu"])
    fixed = loads.build_fixed(m, spec.get("fixed", []))
    left = solve.free_motions(m.xyz, fixed)
    if left:
        raise FeaError(f"고정이 부족합니다. 부품이 아직 {left}가지 방향으로 통째로 움직일 수 있습니다.")
    F = loads.build_forces(m, spec.get("loads", []), mat["rho"])
    K = assemble.stiffness(m.xyz, m.conn, D, progress=progress)
    u, how = solve.static(K, F, fixed, m.xyz, spec.get("solver", "auto"))
    S, vm = stress.nodal_stress(m.xyz, m.conn, D, u)
    return dict(K=K, F=F, fixed=fixed, u=u, how=how, S=S, vm=vm)


def _away_from_fixed(m, fixed):
    """고정한 절점이 들어 있는 요소를 뺀 나머지 절점. 고정 가장자리의 가짜 응력을 피한다."""
    flag = np.zeros(len(m.xyz), bool)
    flag[np.unique(fixed // 3)] = True
    near = np.zeros(len(m.xyz), bool)
    near[np.unique(m.conn[flag[m.conn].any(1)])] = True
    return ~near


def run(path, spec, workdir, progress=lambda p, t: None):
    """spec: 해석 조건(JSON과 같은 모양의 dict). 반환: (요약 dict, 결과 파일 bytes)"""
    t0 = time.time()
    mat = resolve(spec.get("material", "al6061-t6"))
    kind = spec.get("analysis", "static")
    if kind not in ("static", "modal"):
        raise FeaError(f"모르는 해석 종류입니다: {kind}")
    if kind == "static" and not spec.get("loads"):
        raise FeaError("하중을 하나 이상 넣어 주세요.")
    ms = spec.get("mesh", {})
    level = ms.get("level", "normal")
    if level not in LEVELS:
        raise FeaError(f"모르는 메시 단계입니다: {level}")
    target, max_dof = LEVELS[level], int(ms.get("max_dof", 700_000))
    verify = bool(spec.get("verify", True)) and kind == "static"

    progress(0.02, "형상을 읽는 중")
    with meshing.session():
        meshing.load_shape(path)
        volume = sum(meshing.gmsh.model.occ.getMass(3, t) if Path(path).suffix != ".stl" else 0
                     for _, t in meshing.gmsh.model.getEntities(3))
        if not volume:
            volume = meshing.preview()["volume"]
        lo, hi = meshing.bbox()
        progress(0.05, "메시를 만드는 중")
        m = meshing.volume_mesh(volume, target, max_dof, ms.get("size_mm"))
        m, rough = meshing.comparison_pair(m, volume, max_dof) if verify else (m, None)
    t_mesh = time.time() - t0
    span = float(np.linalg.norm(hi - lo))
    summary = {"analysis": kind, "material": mat["name"], "dof": m.dof, "elements": len(m.conn),
               "size_mm": round(m.size, 3), "mass_g": assemble.total_mass(m.xyz, m.conn, mat["rho"]) * 1e6}
    used, tris, owner, lines = _surface(m)
    arrays = {"xyz": m.xyz[used], "tris": tris, "tri_face": owner, "lines": lines}
    checks = []

    if kind == "modal":
        fixed = loads.build_fixed(m, spec.get("fixed", []))
        progress(0.25, "강성과 질량을 조립하는 중")
        K = assemble.stiffness(m.xyz, m.conn, elasticity(mat["E"], mat["nu"]))
        M = assemble.mass(m.xyz, m.conn, mat["rho"])
        progress(0.45, "고유진동수를 구하는 중")
        left = solve.free_motions(m.xyz, fixed)
        f, phi = solve.modal(K, M, fixed, int(spec.get("modes", 6)), left)
        for i in range(len(f)):
            s = phi[:, i].reshape(-1, 3)
            arrays[f"mode{i + 1}"] = (s / np.linalg.norm(s, axis=1).max())[used]    # 최대 1로 맞춤
        summary["frequencies_hz"] = f.tolist()
        Kphi = K @ phi
        gap = Kphi - M @ phi * (2 * np.pi * f)**2           # K phi = w^2 M phi 가 맞는지 다시 넣어 본다
        gap[fixed] = Kphi[fixed] = 0
        bad = (np.linalg.norm(gap, axis=0) / np.linalg.norm(Kphi, axis=0)).max()
        checks.append(_check("residual", bad < 1e-4, "진동 방정식을 만족함" if bad < 1e-4
                             else "진동수 계산의 오차가 큽니다. 메시를 바꿔 보세요."))
        if not len(fixed):
            checks.append(_check("free", True, "고정 없이 공중에 떠 있는 상태로 계산함"))
        elif left:
            checks.append(_check("free", False, f"부품이 아직 {left}가지 방향으로 통째로 움직일 수 있습니다. 그 움직임(0 Hz)은 "
                                 "빼고 보여 줍니다. 일부러 그런 것이 아니면 고정을 더하세요."))
    else:
        progress(0.2, "강성행렬을 조립하고 푸는 중")
        r = _solve_static(m, mat, spec, lambda p: progress(0.2 + 0.2 * p, "강성행렬을 조립하고 푸는 중"))
        u3, vm = r["u"].reshape(-1, 3), r["vm"]
        disp = np.linalg.norm(u3, axis=1)
        i, j = int(vm.argmax()), int(disp.argmax())
        away = _away_from_fixed(m, r["fixed"])
        k = int(np.where(away, vm, -1).argmax())
        react = (r["K"] @ r["u"] - r["F"])
        rsum = np.array([react[r["fixed"][r["fixed"] % 3 == a]].sum() for a in range(3)])
        fsum = r["F"].reshape(-1, 3).sum(0)
        scale = max(np.abs(r["F"]).sum(), 1e-30)
        summary.update(
            solver=r["how"], max_disp_mm=float(disp[j]), max_disp_at=m.xyz[j].tolist(),
            max_vm_mpa=float(vm[i]), max_vm_at=m.xyz[i].tolist(),
            max_vm_away_mpa=float(vm[k]), max_vm_away_at=m.xyz[k].tolist(),
            load_n=fsum.tolist(), reaction_n=rsum.tolist(),
            safety=float(mat["yield"] / vm[i]) if mat["yield"] else None,
            safety_away=float(mat["yield"] / vm[k]) if mat["yield"] else None)
        arrays.update(disp=u3[used], vm=vm[used])

        gap = float(np.abs(rsum + fsum).max() / scale)
        checks.append(_check("balance", gap < 1e-3, "반력과 하중이 맞음" if gap < 1e-3 else
                             f"반력과 하중이 {gap:.1%} 다릅니다. 이 결과는 쓰지 마세요.",
                             None if gap < 1e-3 else "fail"))
        q = None
        if verify and rough is None:
            checks.append(_check("conv_none", False, "이 부품은 메시를 바꿔 비교할 수 없었습니다. "
                                 "최대 응력이 얼마나 정확한지 확인되지 않았습니다."))
        elif verify:
            progress(0.65, "거친 메시로 한 번 더 풀어 비교하는 중")
            q = _solve_static(rough, mat, spec)
            du = abs(np.linalg.norm(q["u"].reshape(-1, 3), axis=1).max() / disp[j] - 1)
            ds = abs(q["vm"].max() / vm[i] - 1)
            da = abs(np.where(_away_from_fixed(rough, q["fixed"]), q["vm"], -1).max() / vm[k] - 1)
            summary["convergence"] = {"coarse_dof": rough.dof, "disp": du, "vm": ds, "vm_away": da}
            checks.append(_check("conv_disp", du < .02, f"메시를 바꿔도 변위가 {du:.1%}만 변함" if du < .02
                                 else f"메시에 따라 변위가 {du:.1%} 변합니다. 더 촘촘하게 계산하세요."))
            checks.append(_check("conv_vm", ds < .05, f"메시를 바꿔도 최대 응력이 {ds:.1%}만 변함" if ds < .05
                                 else f"메시에 따라 최대 응력이 {ds:.1%} 변합니다. 최대 응력 값은 아직 믿지 마세요."))
        if not away[i]:
            checks.append(_check("near_fixed", False, "최대 응력이 고정한 면 바로 옆에 있습니다. "
                                 f"고정면을 뺀 최대 {vm[k]:.1f} MPa도 함께 보세요."))
        if mat["yield"] and vm[i] > mat["yield"]:
            checks.append(_check("yield", False, "응력이 항복강도를 넘었습니다. 실제로는 영구 변형이 생기며, "
                                 "이 계산(선형)의 범위를 벗어납니다."))
        if disp[j] > 0.05 * span:
            checks.append(_check("large", False, "변위가 부품 크기의 5%를 넘습니다. 선형 해석으로는 정확하지 않습니다."))
        if spec.get("ccx"):
            progress(0.85, "CalculiX로 검산하는 중")
            try:
                # 결과 메시가 상한보다 크면, 같은 조건으로 이미 푼 거친 메시에서 두 엔진을 비교한다
                small = q is not None and m.dof > ccx.MAX_DOF
                cm, cr = (rough, q) if small else (m, r)
                d = ccx.cross_check(workdir, cm, mat, cr["F"], cr["fixed"], cr["u"])
                summary["ccx_diff"], summary["ccx_dof"] = d, cm.dof
                where = f"거친 메시({cm.dof:,} 자유도)에서 " if small else ""
                checks.append(_check("ccx", d < 1e-5, f"{where}CalculiX와 변위가 같음 (차이 {d:.0e})" if d < 1e-5
                                     else f"{where}CalculiX와 변위가 {d:.2%} 다릅니다."))
            except FeaError as e:
                checks.append(_check("ccx", False, str(e)))
    summary["checks"] = checks
    summary["seconds"] = {"mesh": round(t_mesh, 2), "total": round(time.time() - t0, 2)}
    progress(0.97, "결과를 정리하는 중")
    return summary, binfile.pack(arrays)
