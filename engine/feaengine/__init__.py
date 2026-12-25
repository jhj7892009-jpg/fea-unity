"""feaengine - 3차원 선형 FEA 엔진 (정적 해석, 고유진동수)

단위는 mm, N, MPa, 초, 톤. 이 묶음을 쓰면 환산 없이 식이 그대로 맞는다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
__version__ = "0.1.0"


class FeaError(Exception):
    """사용자에게 그대로 보여 줄 한국어 오류"""
