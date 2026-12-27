"""CalculiX 검산. 같은 메시와 같은 하중을 CalculiX로 풀어 변위를 비교한다."""
import os
import shutil
import subprocess
from pathlib import Path
import numpy as np
from . import FeaError

NAMES = ["ccx", "ccx_i4_static", "ccx_dynamic", "ccx_static", "ccx_MT", "ccx_2.24", "ccx_2.23", "ccx_2.22", "ccx_2.21"]

MAX_DOF = 250_000       # 검산 상한. 한 스레드로 풀기 때문에 이보다 크면 너무 오래 걸린다


def find():
    """환경 변수 FEA_CCX -> engine/ccx 폴더 -> PATH 순서로 실행 파일을 찾는다"""
    env = os.environ.get("FEA_CCX")
    if env and Path(env).is_file():
        return env
    local = Path(__file__).resolve().parent.parent / "ccx"
    for n in NAMES:
        for p in (local / f"{n}.exe", local / n):
            if p.is_file():
                return str(p)
    return next((p for p in map(shutil.which, NAMES) if p), None)


def write_input(path, mesh, mat, F, fixed):
    with open(path, "w", encoding="ascii") as h:
        h.write("*NODE, NSET=NALL\n")
        for i, (x, y, z) in enumerate(mesh.xyz, 1):
            h.write(f"{i},{x:.12g},{y:.12g},{z:.12g}\n")
        h.write("*ELEMENT, TYPE=C3D10, ELSET=EALL\n")
        for i, c in enumerate(mesh.conn + 1, 1):
            h.write(f"{i}," + ",".join(map(str, c)) + "\n")
        h.write(f"*MATERIAL, NAME=M\n*ELASTIC\n{mat['E']:.12g},{mat['nu']:.12g}\n"
                "*SOLID SECTION, ELSET=EALL, MATERIAL=M\n*STEP\n*STATIC, SOLVER=SPOOLES\n*BOUNDARY\n")
        for d in fixed:
            h.write(f"{d // 3 + 1},{d % 3 + 1}\n")
        h.write("*CLOAD\n")
        for d in np.nonzero(F)[0]:
            h.write(f"{d // 3 + 1},{d % 3 + 1},{F[d]:.14g}\n")
        h.write("*NODE PRINT, NSET=NALL\nU\n*END STEP\n")


def cross_check(workdir, mesh, mat, F, fixed, u, max_dof=MAX_DOF):
    """반환: 최대 변위 기준 상대 차이. 1e-5 이하면 두 엔진이 같은 답을 낸 것이다."""
    exe = find()
    if not exe:
        raise FeaError("CalculiX(ccx)를 찾지 못했습니다. README의 'CalculiX 검산'을 참고하세요.")
    if mesh.dof > max_dof:
        raise FeaError(f"CalculiX 검산은 {max_dof:,} 자유도까지만 합니다.")
    wd = Path(workdir)
    write_input(wd / "check.inp", mesh, mat, F, fixed)
    # 여러 스레드로 돌리면 CalculiX가 가끔 틀린 변위를 낸다 (2.21에서 40번 중 2번). 검산은 정확해야 하므로 하나만 쓴다.
    env = dict(os.environ, **{k: "1" for k in ("OMP_NUM_THREADS", "NUMBER_OF_CPUS", "CCX_NPROC_STIFFNESS",
                                               "CCX_NPROC_RESULTS", "CCX_NPROC_EQUATION_SOLVER")})
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}    # 검은 창 숨기기
    r = subprocess.run([exe, "check"], cwd=wd, capture_output=True, text=True, errors="ignore",
                       env=env, stdin=subprocess.DEVNULL, **flags)
    dat = wd / "check.dat"
    rows = [l.split() for l in dat.read_text(errors="ignore").splitlines()] if dat.is_file() else []
    rows = [x for x in rows if len(x) == 4 and x[0].isdigit()]
    if len(rows) != len(mesh.xyz):
        raise FeaError("CalculiX가 결과를 내지 못했습니다: " + (r.stdout or "")[-300:])
    uc = np.array([[float(v) for v in x[1:]] for x in rows])
    return float(np.abs(uc - u.reshape(-1, 3)).max() / np.abs(uc).max())
