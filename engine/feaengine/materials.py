"""재료 값. 화면에서는 g/cm3로 쓰고, 엔진 안에서는 톤/mm3로 바꾼다 (변환은 여기 한 곳뿐)."""
import json
from pathlib import Path
import numpy as np
from . import FeaError

FILE = Path(__file__).parent / "data" / "materials.json"


def load_all():
    return json.loads(FILE.read_text(encoding="utf-8"))


def resolve(m):
    """재료 이름(id) 또는 직접 입력한 값 {E, nu, rho, yield}를 엔진 단위로 바꾼다."""
    if isinstance(m, str):
        found = [x for x in load_all() if x["id"] == m]
        if not found:
            raise FeaError(f"재료 '{m}'을(를) 찾을 수 없습니다.")
        m = found[0]
    try:
        E, nu, rho = float(m["E"]), float(m["nu"]), float(m["rho"])
        sy = float(m.get("yield") or 0)
    except (KeyError, TypeError, ValueError):
        raise FeaError("재료 값(E, 푸아송비, 밀도)을 숫자로 넣어 주세요.")
    if not (E > 0 and rho > 0 and 0 <= nu < 0.495):
        raise FeaError("재료 값이 범위를 벗어났습니다. E와 밀도는 0보다 크고, 푸아송비는 0~0.49여야 합니다.")
    if not (sy >= 0 and np.isfinite([E, rho, sy]).all()):
        raise FeaError("강도는 0보다 커야 합니다. 모르면 0을 넣으세요. 그러면 안전율은 계산하지 않습니다.")
    return {"name": m.get("name", "직접 입력"), "E": E, "nu": nu, "rho": rho * 1e-9, "yield": sy}


def elasticity(E, nu):
    """응력-변형률 행렬 D (6x6). 순서: xx yy zz xy yz zx"""
    lam = E * nu / ((1 + nu) * (1 - 2 * nu))
    mu = E / (2 * (1 + nu))
    D = np.zeros((6, 6))
    D[:3, :3] = lam
    D[[0, 1, 2], [0, 1, 2]] += 2 * mu
    D[[3, 4, 5], [3, 4, 5]] = mu
    return D
