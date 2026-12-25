"""답을 아는 문제 7개"""
import pytest
from feaengine import ccx, verify


@pytest.mark.parametrize("name", list(verify.PROBLEMS))
def test_benchmark(name):
    if name == "CalculiX 비교" and not ccx.find():
        pytest.skip("CalculiX 없음")
    want, got, tol, _ = verify.PROBLEMS[name]()
    assert verify.judge(want, got, tol), f"{name}: 기준 {want}, 계산 {got}"
