"""변위 -> 응력"""
import numpy as np
from .element import NODE_L, b_matrix, geometry


def von_mises(S):
    x, y, z, xy, yz, zx = S.T
    return np.sqrt(.5 * ((x - y)**2 + (y - z)**2 + (z - x)**2) + 3 * (xy**2 + yz**2 + zx**2))


def nodal_stress(xyz, conn, D, u, chunk=50000):
    """요소마다 절점 위치의 응력을 구하고, 절점에서 만나는 요소끼리 평균한다.
    반환: 응력 (n x 6: xx yy zz xy yz zx), 폰미세스 (n)"""
    S, cnt = np.zeros((len(xyz), 6)), np.zeros(len(xyz))
    U = u.reshape(-1, 3)
    for s in range(0, len(conn), chunk):
        c = conn[s:s + chunk]
        ue, (dLdx, _) = U[c].reshape(len(c), -1), geometry(xyz, c)
        for a, L in enumerate(NODE_L):
            np.add.at(S, c[:, a], np.einsum("ij,ejk,ek->ei", D, b_matrix(L, dLdx), ue, optimize=True))
            np.add.at(cnt, c[:, a], 1)
    S /= cnt[:, None]
    return S, von_mises(S)
