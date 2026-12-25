"""형상 읽기와 메시. Gmsh를 부르는 곳은 이 파일뿐이다."""
import os
import shutil
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
import gmsh
from . import FeaError

STEP_EXT, STL_EXT = {".step", ".stp"}, {".stl"}
MIN_RATIO = 1.8     # 메시 비교에 필요한 자유도 차이 (요소 크기로는 약 1.2배)


@dataclass
class Mesh:
    xyz: np.ndarray                 # 절점 좌표 (n x 3, mm)
    conn: np.ndarray                # 사면체 연결 (ne x 10)
    faces: dict = field(default_factory=dict)   # CAD 면 번호 -> 삼각형 (nt x 6)
    size: float = 0.0               # 요소 크기 (mm)
    curvature: float = 16           # 원 한 바퀴를 나눈 수

    @property
    def dof(self):
        return 3 * len(self.xyz)


@contextmanager
def session():
    """gmsh를 켜고, 오류가 나도 반드시 끈다"""
    gmsh.initialize(interruptible=False)
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setNumber("Geometry.OCCBoundsUseStl", 1)
    try:
        yield
    finally:
        gmsh.finalize()


def import_copy(path, workdir):
    """원본을 작업 폴더에 영문 이름으로 복사한다 (한글 경로에서 STEP 읽기가 실패하는 일을 막음)"""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in STEP_EXT | STL_EXT:
        raise FeaError("STEP(.step, .stp) 또는 STL(.stl) 파일만 열 수 있습니다.")
    if not path.is_file():
        raise FeaError(f"파일을 찾을 수 없습니다: {path}")
    name = "model.step" if ext in STEP_EXT else "model.stl"
    dst = Path(workdir) / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    if path.resolve() != dst.resolve():
        shutil.copyfile(path, dst)
    return dst


def load_shape(path):
    """파일을 gmsh 모델로 읽는다. 같은 파일이면 면 번호는 항상 같다."""
    path = Path(path)
    old = os.getcwd()
    os.chdir(path.parent)
    try:
        if path.suffix.lower() in STEP_EXT:
            gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
            try:
                gmsh.model.occ.importShapes(path.name, highestDimOnly=True)
                gmsh.model.occ.synchronize()
            except Exception as e:
                raise FeaError(f"STEP 파일을 읽지 못했습니다: {e}")
        else:
            check_watertight(read_stl(path))
            try:
                gmsh.merge(path.name)
                gmsh.model.mesh.classifySurfaces(np.radians(40), True, True, np.radians(180))
                gmsh.model.mesh.createGeometry()
                loop = gmsh.model.geo.addSurfaceLoop([t for _, t in gmsh.model.getEntities(2)])
                gmsh.model.geo.addVolume([loop])
                gmsh.model.geo.synchronize()
            except Exception as e:
                raise FeaError(f"STL 표면을 부피로 만들지 못했습니다. STEP으로 내보내 다시 시도하세요. ({e})")
    finally:
        os.chdir(old)
    vols = gmsh.model.getEntities(3)
    if not vols:
        raise FeaError("부피가 있는 솔리드가 없습니다. 면만 있는 파일이면 CAD에서 솔리드로 바꿔 주세요.")
    if len(vols) > 1:
        raise FeaError(f"부품이 {len(vols)}개 들어 있습니다. 지금은 부품 하나만 해석할 수 있습니다.")


# ------------------------------------------------------------------ STL
def read_stl(path):
    """STL 삼각형 좌표 (n x 3 x 3). 이진과 글자 형식을 모두 읽는다."""
    raw = Path(path).read_bytes()
    n = int.from_bytes(raw[80:84], "little") if len(raw) >= 84 else -1
    if n > 0 and len(raw) == 84 + 50 * n:
        rec = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)
        return rec["v"].astype(float)
    v = [l.split()[1:4] for l in raw.decode("ascii", "ignore").splitlines() if l.strip().startswith("vertex")]
    if not v or len(v) % 3:
        raise FeaError("STL 파일이 손상되었거나 비어 있습니다.")
    return np.array(v, float).reshape(-1, 3, 3)


def check_watertight(tri):
    """모든 모서리를 정확히 삼각형 두 개가 나눠 가져야 닫힌 표면이다"""
    p = tri.reshape(-1, 3)
    tol = max(np.ptp(p, axis=0).max(), 1e-9) * 1e-6
    _, idx = np.unique(np.round(p / tol).astype(np.int64), axis=0, return_inverse=True)
    t = idx.reshape(-1, 3)
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
    e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    _, c = np.unique(e, axis=0, return_counts=True)
    bad = int((c != 2).sum())
    if bad:
        raise FeaError(f"STL 표면이 닫혀 있지 않습니다 (문제가 있는 모서리 {bad}개). STEP 파일을 쓰는 것을 권합니다.")


# ------------------------------------------------------------------ 미리보기
def _node_index():
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    index = np.zeros(int(tags.max()) + 1, dtype=np.int64)
    index[tags.astype(np.int64)] = np.arange(len(tags))
    return xyz.reshape(-1, 3), index


def preview():
    """면을 고를 수 있는 표면 삼각형과 모서리 선, 면 정보를 만든다"""
    lo, hi = bbox()
    gmsh.option.setNumber("Mesh.MeshSizeMax", np.linalg.norm(hi - lo) / 25)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 24)
    try:
        gmsh.model.mesh.generate(2)
    except Exception as e:
        raise FeaError(f"표면을 나누지 못했습니다: {e}")
    xyz, index = _node_index()
    tris, ids, info = [], [], []
    for _, tag in gmsh.model.getEntities(2):
        _, c = gmsh.model.mesh.getElementsByType(2, tag)
        t = index[c.astype(np.int64)].reshape(-1, 3)
        if not len(t):
            continue
        a = xyz[t]
        n = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]) / 2
        area = np.linalg.norm(n, axis=1)
        kind = gmsh.model.getType(2, tag)
        info.append({"id": int(tag), "area": float(area.sum()),
                     "center": ((a.mean(1) * area[:, None]).sum(0) / area.sum()).tolist(),
                     "kind": {"Plane": "평면", "Cylinder": "원통", "Cone": "원뿔",
                              "Sphere": "구", "Torus": "토러스"}.get(kind, "곡면")})
        tris.append(t); ids.append(np.full(len(t), tag))
    lines = []
    for _, tag in gmsh.model.getEntities(1):
        _, c = gmsh.model.mesh.getElementsByType(1, tag)
        lines.append(index[c.astype(np.int64)].reshape(-1, 2))
    tris, ids = np.vstack(tris), np.concatenate(ids)
    lines = np.vstack(lines) if lines else np.zeros((0, 2), np.int64)
    a = xyz[tris]                       # 부피 = 표면 삼각형이 원점과 이루는 사면체의 합
    volume = abs(np.einsum("ij,ij->i", a[:, 0], np.cross(a[:, 1], a[:, 2])).sum()) / 6
    return dict(xyz=xyz, tris=tris, tri_face=ids, lines=lines, faces=info,
                bbox=[lo.tolist(), hi.tolist()], volume=float(volume))


def bbox():
    b = np.array(gmsh.model.getBoundingBox(-1, -1))
    return b[:3], b[3:]


# ------------------------------------------------------------------ 부피 메시
def _generate(size, curvature=16):
    gmsh.model.mesh.clear()
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size / 8)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", curvature)      # 원 한 바퀴를 나누는 수
    gmsh.option.setNumber("Mesh.SecondOrderLinear", 1)      # 변을 직선으로 (엔진의 가정과 맞춤)
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    m = extract(size)
    m.curvature = curvature
    return m


def extract(size=0.0):
    """지금 gmsh에 있는 2차 메시를 Mesh로 꺼낸다"""
    xyz, index = _node_index()
    _, c = gmsh.model.mesh.getElementsByType(11)
    if not len(c):
        raise FeaError("사면체를 만들지 못했습니다. 메시를 더 촘촘하게 해 보세요.")
    # gmsh는 마지막 두 중간절점 순서가 반대라서 바꿔 준다
    conn = index[c.astype(np.int64)].reshape(-1, 10)[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]
    used = np.unique(conn)
    remap = -np.ones(len(xyz), dtype=np.int64)
    remap[used] = np.arange(len(used))
    faces = {}
    for _, tag in gmsh.model.getEntities(2):
        _, fc = gmsh.model.mesh.getElementsByType(9, tag)
        faces[int(tag)] = remap[index[fc.astype(np.int64)]].reshape(-1, 6)
    return Mesh(xyz[used], remap[conn], faces, size)


def volume_mesh(volume, target_dof, max_dof=700_000, size=None, tries=4):
    """목표 자유도에 맞는 요소 크기를 찾아 메시를 만든다. size를 주면 그 크기를 그대로 쓴다."""
    h = size or (20 * volume / target_dof) ** (1 / 3)
    err, m, curvature = None, None, 16
    for i in range(tries):
        try:
            m = _generate(h, curvature)
            err = None
        except FeaError as e:
            err = e
        except Exception as e:                  # 형상이 까다로우면 크기를 바꿔 다시
            err = FeaError(f"메시를 만들지 못했습니다: {e}")
        if err:
            h *= 0.8
            continue
        ratio = m.dof / target_dof
        if size or 0.6 < ratio < 1.5:
            break
        h *= np.clip(ratio ** (1 / 2.5), 0.5, 2.0)
        if i and ratio > 1.5:                   # 구멍이 아주 많은 부품: 구멍 둘레를 덜 촘촘하게
            curvature = max(8, int(curvature * 0.7))
    if err and m is None:
        raise err
    if m.dof > max_dof:
        raise FeaError(f"자유도가 {m.dof:,}개로 상한 {max_dof:,}개를 넘습니다. 메시를 더 거칠게 하세요.")
    return m


def comparison_pair(m, volume, max_dof=700_000, limit=300_000):
    """메시 비교에 쓸 (촘촘한 메시, 거친 메시). 자유도가 MIN_RATIO배 이상 차이 나야 비교에 뜻이 있다.
    구멍이 많은 부품은 더 거칠게 만들 수 없으므로, 반대로 더 촘촘한 메시를 만들어 그것을 결과로 쓴다.
    limit을 넘어 계산이 너무 커지면 거친 메시 자리에 None을 돌려준다."""
    try:
        rough = volume_mesh(volume, max(m.dof / 3, 6000), max_dof)
        if m.dof >= MIN_RATIO * rough.dof:
            return m, rough
    except FeaError:
        pass
    limit = min(limit, max_dof)
    for i in range(1, 8):
        if MIN_RATIO * m.dof > limit:
            break
        try:
            finer = _generate(m.size / 1.25**i, m.curvature * 1.25**min(i, 3))
        except Exception:                       # 촘촘한 메시가 실패해도 원래 결과는 보여 준다
            continue
        if finer.dof > limit:
            break
        if finer.dof >= MIN_RATIO * m.dof:
            return finer, m
    return m, None
