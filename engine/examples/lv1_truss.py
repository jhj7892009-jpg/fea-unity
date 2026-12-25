"""LV1 연습: 막대 3개 트러스. FEA의 조립과 풀이가 어떻게 돌아가는지 가장 작은 예로 본다.

        2 (P: 아래로 1000 N)          절점 0: 완전 고정, 절점 1: y만 고정
       / \\                            모든 막대: E = 200000 MPa, 단면적 A = 100 mm2
      /   \\
     0-----1      밑변 1000 mm, 양쪽 빗변은 45도

실행: python examples/lv1_truss.py
"""
import numpy as np

node = np.array([[0, 0], [1000, 0], [500, 500]], float)     # 절점 좌표
bar = [(0, 1), (0, 2), (1, 2)]                               # 막대가 잇는 절점
E, A, P = 200000., 100., 1000.

K = np.zeros((6, 6))                                         # 절점 3개 x 방향 2개
for i, j in bar:
    d = node[j] - node[i]
    L = np.linalg.norm(d)
    c = d / L                                                # 막대 방향
    t = np.concatenate([-c, c])                              # 양 끝 변위 -> 늘어난 길이
    dof = [2 * i, 2 * i + 1, 2 * j, 2 * j + 1]
    K[np.ix_(dof, dof)] += E * A / L * np.outer(t, t)        # 막대 강성을 전체에 더함 (조립)

F = np.zeros(6)
F[5] = -P
fixed, free = [0, 1, 3], [2, 4, 5]
u = np.zeros(6)
u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])    # 고정 안 된 것만 풀기

force = []
for i, j in bar:
    d = node[j] - node[i]
    L = np.linalg.norm(d)
    force.append(E * A / L * (d / L) @ (u[2 * j:2 * j + 2] - u[2 * i:2 * i + 2]))

# 손계산: 꼭대기의 힘 평형 -> 빗변 압축 P/(2 sin45), 밑변 인장 P/2
hand = [P / 2, -P / np.sqrt(2), -P / np.sqrt(2)]
for name, f, h in zip(["밑변", "왼쪽 빗변", "오른쪽 빗변"], force, hand):
    print(f"{name}: 계산 {f:8.2f} N, 손계산 {h:8.2f} N")
print(f"꼭대기 처짐: {-u[5]:.5f} mm, 반력 y: {(K @ u - F)[[1, 3]].round(2)} N")
assert np.allclose(force, hand)
