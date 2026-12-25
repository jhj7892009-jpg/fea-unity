"""10절점 사면체(TET10). 형상함수, 변형률 행렬 B, 적분점, 질량행렬"""
from itertools import product
from math import factorial
import numpy as np

EDGES = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]    # 중간절점 4~9가 놓인 변
_A, _B = 0.5854101966249685, 0.1381966011250105
GAUSS = [((_A, _B, _B, _B), .25), ((_B, _A, _B, _B), .25),
         ((_B, _B, _A, _B), .25), ((_B, _B, _B, _A), .25)]  # 적분점 4개
NODE_L = [tuple(np.eye(4)[i]) for i in range(4)] + \
         [tuple((np.eye(4)[a] + np.eye(4)[b]) / 2) for a, b in EDGES]   # 절점의 부피좌표


def shape_grad(L):
    """부피좌표 L에서 형상함수의 기울기 dN/dL (10 x 4)"""
    g = np.zeros((10, 4))
    for i in range(4):
        g[i, i] = 4 * L[i] - 1
    for k, (a, b) in enumerate(EDGES):
        g[4 + k, a], g[4 + k, b] = 4 * L[b], 4 * L[a]
    return g


def geometry(xyz, conn):
    """모든 요소의 dL/dx (ne x 4 x 3)와 부피. 변이 직선이라 요소 안에서 일정하다."""
    M = np.ones((len(conn), 4, 4))
    M[:, :, 1:] = xyz[conn[:, :4]]
    return np.transpose(np.linalg.inv(M)[:, 1:, :], (0, 2, 1)), np.abs(np.linalg.det(M)) / 6


def b_matrix(L, dLdx):
    """변위 -> 변형률 행렬 B (ne x 6 x 30)"""
    dN = np.einsum("al,elx->eax", shape_grad(L), dLdx)
    B = np.zeros((len(dN), 6, 30))
    x, y, z = dN[..., 0], dN[..., 1], dN[..., 2]
    B[:, 0, 0::3] = x; B[:, 1, 1::3] = y; B[:, 2, 2::3] = z
    B[:, 3, 0::3] = y; B[:, 3, 1::3] = x
    B[:, 4, 1::3] = z; B[:, 4, 2::3] = y
    B[:, 5, 0::3] = z; B[:, 5, 2::3] = x
    return B


def _unit_mass():
    """부피 1, 밀도 1인 요소의 질량행렬 (10 x 10). 적분식 a!b!c!d!3!/(a+b+c+d+3)!"""
    poly = []
    for i in range(4):
        e = [0] * 4; e[i] = 1
        e2 = [0] * 4; e2[i] = 2
        poly.append({tuple(e2): 2., tuple(e): -1.})
    for a, b in EDGES:
        e = [0] * 4; e[a] = e[b] = 1
        poly.append({tuple(e): 4.})
    M = np.zeros((10, 10))
    for i, j in product(range(10), repeat=2):
        for (p, cp), (q, cq) in product(poly[i].items(), poly[j].items()):
            e = [s + t for s, t in zip(p, q)]
            M[i, j] += cp * cq * 6 * np.prod([factorial(v) for v in e]) / factorial(sum(e) + 3)
    return M


UNIT_MASS = _unit_mass()
