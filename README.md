# FEA Unity

STEP이나 STL 부품을 열어 응력, 변형, 안전율, 고유진동수를 보는 무료 프로그램입니다. 화면은 Unity, 계산은 직접 만든 Python 엔진이 합니다.

## 설치 (처음 한 번)

1. Python 3.10 ~ 3.14 (64비트)를 [python.org](https://www.python.org/downloads/)에서 설치합니다.
2. `engine/setup_engine.bat`을 더블클릭합니다. 약 300MB를 받고 검증 문제까지 풀어 봅니다. 실험용 Python(3.13t)이 함께 있어도 일반 버전을 자동으로 고릅니다.
3. Unity Hub에서 **Add → Add project from disk**로 `unity` 폴더를 엽니다 (Unity 6000.0.22f1).
4. **Play**를 누릅니다. 왼쪽 위에 "파일을 열어 주세요"가 나오면 준비가 끝난 것입니다.

## 쓰는 순서

1. **예제 브래킷**을 누르거나 내 STEP 파일을 엽니다.
2. 재료를 고릅니다.
3. 볼트 구멍 두 개를 클릭하고 **고른 면 고정**, 앞 구멍을 클릭하고 힘 Z에 `-150`을 넣어 **힘 추가**를 누릅니다.
4. **계산 시작**을 누릅니다. 예제를 '거칠게'로 풀면 최대 76.1 MPa, 0.4977 mm가 나옵니다.

## 폴더

| 폴더 | 내용 |
| --- | --- |
| `engine/feaengine` | 계산 엔진: 메시(mesh), 요소(element), 조립(assemble), 하중(loads), 풀이(solve), 응력(stress), 전체 순서(analysis), 서버(server) |
| `engine/tests` | 자동 시험 |
| `engine/examples` | 예제 브래킷, LV1 트러스 연습 |
| `unity/Packages/com.feaunity.viewer/Client` | 엔진을 켜고 통신하는 C# (Unity 기능을 쓰지 않음) |
| `unity/Packages/com.feaunity.viewer/Runtime` | 화면: FeaApp(전체), ModelView(3D), OrbitCamera(시점), Ui(버튼) |

## 다른 Unity 프로젝트에 넣기

1. `unity/Packages/com.feaunity.viewer` 폴더를 그 프로젝트의 `Packages` 폴더에 복사합니다.
2. 메뉴 **FEA → 지금 씬에 FEA 화면 추가**를 누릅니다.
3. FEA App의 **Engine Folder**에 이 저장소의 `engine` 폴더 경로를 넣습니다.

## CalculiX 검산 (선택)

[dhondt.de](https://www.dhondt.de/)에서 Windows용 `calculix_2.24_4win.zip`(약 47MB)을 받아, 안에 있는 `ccx_i4_static.exe` 하나만 `engine/ccx` 폴더에 넣습니다. 다른 곳에 둔 CalculiX를 쓰려면 환경 변수 `FEA_CCX`에 전체 경로를 넣습니다. 인식되면 다음 Play부터 화면에 **CalculiX 검산** 버튼이 생깁니다.

## Unity 없이 쓰기

`engine` 폴더에서 실행합니다.

```
.venv\Scripts\python -m feaengine faces examples\bracket.step
.venv\Scripts\python -m feaengine solve examples\bracket.step examples\bracket.json
.venv\Scripts\python -m feaengine verify
```

자동 시험: `.venv\Scripts\python -m pip install -r requirements-dev.txt` 후 `.venv\Scripts\python -m pytest tests`

## 계산할 수 있는 것과 없는 것

- 됩니다: 부품 하나, 등방성 재료, 선형 정적 해석, 고유진동수
- 안 됩니다: 조립체와 접촉, 항복 이후의 변형, 큰 변형, 피로, 3D프린팅 층 방향 강도
- 사람이 다칠 수 있는 부품은 이 결과만으로 정하지 말고 하중 시험으로 확인하세요.

## 라이선스

GPL-3.0-or-later. Gmsh가 GPL이라 엔진을 Unity 안에 넣지 않고 별도 프로그램으로 실행합니다. Unity 쪽 코드에는 Unity와 함께 배포할 수 있는 예외가 붙어 있습니다(`unity/Packages/com.feaunity.viewer/LICENSE.md`). 배포할 때 Intel MKL(PyPardiso가 사용)은 함께 묶지 말고, 사용자가 `setup_engine.bat`으로 받게 하세요.
