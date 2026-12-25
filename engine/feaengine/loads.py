"""화면에서 준 하중과 고정을 절점력 F와 고정 자유도로 바꾼다"""
import numpy as np
from . import FeaError
from .element import UNIT_MASS, geometry

G = 9806.65         # 중력가속도 mm/s2


def _tris(mesh, face_ids):
    miss = [f for f in face_ids if f not in mesh.faces]
    if miss:
        raise FeaError(f"면 번호 {miss}이(가) 모델에 없습니다.")
    if not face_ids:
        raise FeaError("면을 하나 이상 골라 주세요.")
    return [mesh.faces[f] for f in face_ids]


def _area_vectors(mesh, tri, inside):
    """삼각형마다 바깥쪽을 향하는 면적 벡터"""
    p = mesh.xyz[tri[:, :3]]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) / 2
    flip = np.einsum("ij,ij->i", n, p.mean(1) - inside) < 0
    n[flip] *= -1
    return n


def _inside_points(mesh, tri):
    """면 삼각형이 붙어 있는 사면체의 중심. 어느 쪽이 안쪽인지 판단하는 데 쓴다."""
    c = mesh.conn[:, :4]
    f = np.sort(np.concatenate([c[:, [0, 1, 2]], c[:, [0, 1, 3]], c[:, [0, 2, 3]], c[:, [1, 2, 3]]]), axis=1)
    n = len(mesh.xyz)
    key = (f[:, 0] * n + f[:, 1]) * n + f[:, 2]
    t = np.sort(tri[:, :3], axis=1)
    k = (t[:, 0] * n + t[:, 1]) * n + t[:, 2]
    order = np.argsort(key)
    elem = order[np.searchsorted(key[order], k)] % len(c)
    return mesh.xyz[c[elem]].mean(1)


def _spread(F, tri, per_tri):
    """삼각형이 받는 힘을 절점으로. 2차 삼각형은 변 가운데 절점 3개가 1/3씩 받는다 (이론값)"""
    for a in range(3, 6):
        for k in range(3):
            np.add.at(F, 3 * tri[:, a] + k, per_tri[:, k] / 3)


def build_forces(mesh, loads, rho):
    """하중 목록 -> F. 종류: force(N), pressure(MPa, 양수면 누르는 방향), gravity(g 배수)"""
    F = np.zeros(mesh.dof)
    for ld in loads:
        kind = ld.get("type")
        if kind == "force":
            tri = np.vstack(_tris(mesh, ld["faces"]))
            p = mesh.xyz[tri[:, :3]]
            area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
            _spread(F, tri, np.outer(area / area.sum(), np.asarray(ld["newton"], float)))
        elif kind == "pressure":
            tri = np.vstack(_tris(mesh, ld["faces"]))
            _spread(F, tri, -float(ld["mpa"]) * _area_vectors(mesh, tri, _inside_points(mesh, tri)))
        elif kind == "gravity":
            _, vol = geometry(mesh.xyz, mesh.conn)
            share = UNIT_MASS.sum(1)                        # 요소 질량이 절점으로 나뉘는 비율
            for k, g in enumerate(ld["g"]):
                np.add.at(F, 3 * mesh.conn + k, np.outer(rho * vol * float(g) * G, share))
        else:
            raise FeaError(f"모르는 하중 종류입니다: {kind}")
    return F


def build_fixed(mesh, fixed):
    """고정 목록 -> 고정 자유도 번호 (정렬된 배열)"""
    dofs = []
    for fx in fixed:
        nodes = np.unique(np.vstack(_tris(mesh, fx["faces"])))
        axes = ["xyz".index(d) for d in fx.get("dirs", "xyz")]
        if not axes:
            raise FeaError("고정할 방향을 하나 이상 골라 주세요.")
        dofs.append((3 * nodes[:, None] + np.array(axes)).ravel())
    return np.unique(np.concatenate(dofs)) if dofs else np.zeros(0, np.int64)
