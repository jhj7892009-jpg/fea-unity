"""K u = F 풀이와 고유진동수. 작은 모델은 직접법, 큰 모델은 반복법."""
import numpy as np
import scipy.sparse.linalg as spla
from . import FeaError

try:
    import pypardiso
except Exception:
    pypardiso = None
try:
    import pyamg
except Exception:
    pyamg = None

BIG = 300_000       # 이 자유도를 넘으면 반복법 (32GB PC 기준)


def rigid_modes(xyz):
    """강체 운동 6개 (이동 3 + 회전 3), n x 6"""
    R = np.zeros((3 * len(xyz), 6))
    x, y, z = (xyz - xyz.mean(0)).T
    for k in range(3):
        R[k::3, k] = 1
    R[0::3, 3], R[1::3, 3] = -y, x
    R[1::3, 4], R[2::3, 4] = -z, y
    R[0::3, 5], R[2::3, 5] = z, -x
    return R


def free_motions(xyz, fixed):
    """고정했는데도 남아 있는 강체 운동의 수. 0이어야 정적 해석을 할 수 있다."""
    if not len(fixed):
        return 6
    R = rigid_modes(xyz)
    R[:, 3:] /= max(np.ptp(xyz, axis=0).max(), 1e-9)
    s = np.linalg.svd(R[fixed], compute_uv=False)
    return int(6 - (s > 1e-6 * s[0]).sum())


def _direct(A, b):
    return pypardiso.spsolve(A, b) if pypardiso else spla.spsolve(A.tocsc(), b)


def _iterative(A, b, B):
    """AMG로 가속한 CG. 수렴하지 않으면 None"""
    bs = (3, 3) if A.shape[0] % 3 == 0 else (1, 1)
    ml = pyamg.smoothed_aggregation_solver(A.tobsr(bs), B=B, strength=("symmetric", {"theta": 0.0}))
    x = ml.solve(b, tol=1e-9, accel="cg", maxiter=1000)
    return x if np.linalg.norm(b - A @ x) <= 1e-7 * np.linalg.norm(b) else None


def static(K, F, fixed, xyz, method="auto"):
    """고정 자유도를 뺀 나머지를 푼다. 반환: (변위 u, 쓴 방법 이름)"""
    n = K.shape[0]
    free = np.setdiff1d(np.arange(n), fixed)
    A, b, u = K[free][:, free].tocsr(), F[free], np.zeros(n)
    if not np.any(b):
        raise FeaError("하중이 0입니다. 고정한 면에만 하중을 주었는지도 확인하세요.")
    want_iter = method == "iterative" or (method == "auto" and n > BIG)
    # 방향별 고정이면 절점마다 3개가 남지 않아 블록 반복법을 쓰기 어렵다 -> 직접법
    whole = len(fixed) % 3 == 0 and np.array_equal(np.unique(fixed // 3) * 3, fixed[::3])
    if want_iter and pyamg and whole:
        x = _iterative(A, b, rigid_modes(xyz)[free])
        if x is not None:
            u[free] = x
            return u, "반복법 (AMG+CG)"
    u[free] = _direct(A, b)
    if not np.isfinite(u).all():
        raise FeaError("해를 구하지 못했습니다. 고정 조건을 확인하세요.")
    return u, "직접법 (PARDISO)" if pypardiso else "직접법 (SuperLU)"


def modal(K, M, fixed, count=6, left=None):
    """낮은 고유진동수부터 count개. 반환: (진동수 Hz, 모양 n x count)
    left: 남아 있는 강체 운동의 수(free_motions). 그만큼의 0 Hz를 빼고 돌려준다."""
    n = K.shape[0]
    free = np.setdiff1d(np.arange(n), fixed)
    A, B = K[free][:, free].tocsc(), M[free][:, free].tocsc()
    skip = left if left is not None else 0 if len(fixed) else 6
    # 움직일 수 있는 방향이 남으면 K가 특이행렬이라 기준점을 살짝 아래로 옮긴다
    sigma = 0.0 if not skip else -1e-7 * A.diagonal().sum() / B.diagonal().sum()
    S = (A - sigma * B).tocsr()
    op = None
    if pypardiso:
        f = pypardiso.factorized(S)
        op = spla.LinearOperator(S.shape, matvec=lambda v: f(np.ravel(v)), dtype=float)
    w2, v = spla.eigsh(A, k=count + skip, M=B, sigma=sigma, OPinv=op)
    order = np.argsort(w2)[skip:]
    phi = np.zeros((n, len(order)))
    phi[free] = v[:, order]
    return np.sqrt(np.maximum(w2[order], 0)) / (2 * np.pi), phi
