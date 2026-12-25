"""요소 행렬을 전체 희소행렬로 더한다"""
import numpy as np
import scipy.sparse as sp
from .element import GAUSS, UNIT_MASS, b_matrix, geometry


def _add(total, Ke, dof, n):
    i = np.repeat(dof, 30, axis=1).ravel()
    j = np.tile(dof, (1, 30)).ravel()
    return total + sp.csr_matrix((Ke.ravel(), (i, j)), shape=(n, n))


def stiffness(xyz, conn, D, chunk=20000, progress=None):
    """K = 합(B^T D B * 부피 * 가중치). 2만 요소씩 나눠 메모리를 아낀다."""
    n = 3 * len(xyz)
    K = sp.csr_matrix((n, n))
    for s in range(0, len(conn), chunk):
        c = conn[s:s + chunk]
        dLdx, vol = geometry(xyz, c)
        Ke = np.zeros((len(c), 30, 30))
        for L, w in GAUSS:
            B = b_matrix(L, dLdx)
            Ke += np.einsum("eki,kl,elj,e->eij", B, D, B, vol * w, optimize=True)
        K = _add(K, Ke, (3 * c[:, :, None] + np.arange(3)).reshape(len(c), -1), n)
        if progress:
            progress(min(1.0, (s + chunk) / len(conn)))
    return K


def mass(xyz, conn, rho, chunk=20000):
    """질량행렬 M (진동 해석과 중력에 사용)"""
    n = 3 * len(xyz)
    M = sp.csr_matrix((n, n))
    unit = np.kron(UNIT_MASS, np.eye(3))
    for s in range(0, len(conn), chunk):
        c = conn[s:s + chunk]
        _, vol = geometry(xyz, c)
        M = _add(M, unit[None] * (rho * vol)[:, None, None],
                 (3 * c[:, :, None] + np.arange(3)).reshape(len(c), -1), n)
    return M


def total_mass(xyz, conn, rho):
    return float(rho * geometry(xyz, conn)[1].sum())
