"""Unity가 쓰는 순서 그대로: 모델 열기 -> 작업 -> 진행률 -> 결과, 취소, 잘못된 열쇠"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
import pytest
from feaengine import binfile, server

ROOT = Path(__file__).parent.parent
BRACKET = ROOT / "examples" / "bracket.step"


@pytest.fixture(scope="module")
def call():
    p = subprocess.Popen([sys.executable, "-m", "feaengine", "serve", "--watch-stdin"], cwd=ROOT,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    word, port, token = p.stdout.readline().split()
    assert word == "FEA_READY"

    def go(verb, path, body=None, key=token, raw=False):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=verb,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"X-Fea-Token": key})
        with urllib.request.urlopen(r, timeout=120) as a:
            d = a.read()
        return d if raw else json.loads(d)
    yield go
    p.stdin.close()                         # Unity가 꺼진 상황: 엔진도 스스로 꺼져야 한다
    assert p.wait(15) == 0


def spec(model, **kw):
    return {"model": model, "mesh": {"size_mm": 4}, "verify": False, "fixed": [{"faces": [6, 7]}],
            "loads": [{"type": "force", "faces": [12], "newton": [0, 0, -150]}], **kw}


def finish(call, job):
    for _ in range(600):
        s = call("GET", f"/jobs/{job}")
        if s["state"] not in ("waiting", "running"):
            return s
        time.sleep(.1)
    raise TimeoutError


def test_full_flow_and_order(call):
    assert call("GET", "/health")["version"]
    assert len(call("GET", "/materials")["materials"]) == 3
    m = call("POST", "/models", {"path": str(BRACKET)})
    assert len(m["faces"]) == 12
    a, _ = binfile.unpack(call("GET", f"/models/{m['id']}/preview", raw=True))
    assert set(a["tri_face"]) == {f["id"] for f in m["faces"]}
    jobs = [call("POST", "/jobs", spec(m["id"]))["job"] for _ in range(5)]
    assert [call("GET", f"/jobs/{j}")["state"] for j in jobs[1:]] == ["waiting"] * 4    # 하나씩만 계산
    done = [finish(call, j) for j in jobs]
    assert all(d["state"] == "done" for d in done)
    assert len({round(d["summary"]["max_disp_mm"], 9) for d in done}) == 1
    a, _ = binfile.unpack(call("GET", f"/jobs/{jobs[0]}/result", raw=True))
    assert a["vm"].max() > 0


def test_cancel(call):
    m = call("POST", "/models", {"path": str(BRACKET)})["id"]
    j = call("POST", "/jobs", spec(m, mesh={"level": "fine"}))["job"]
    while call("GET", f"/jobs/{j}")["state"] == "waiting":
        time.sleep(.05)
    assert call("DELETE", f"/jobs/{j}")["state"] == "cancelled"
    assert finish(call, call("POST", "/jobs", spec(m))["job"])["state"] == "done"       # 다음 작업은 정상


def test_failure_message_reaches_user(call):
    m = call("POST", "/models", {"path": str(BRACKET)})["id"]
    s = finish(call, call("POST", "/jobs", spec(m, fixed=[]))["job"])
    assert s["state"] == "failed" and "고정이 부족" in s["message"]


@pytest.mark.parametrize("verb, path, body, code", [
    ("POST", "/models", {"path": "없는파일.step"}, 400), ("GET", "/jobs/nope", None, 404), ("GET", "/x", None, 404)])
def test_bad_requests(call, verb, path, body, code):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(verb, path, body)
    assert e.value.code == code


def test_wrong_token(call):
    with pytest.raises(urllib.error.HTTPError) as e:
        call("POST", "/models", {"path": str(BRACKET)}, key="wrong")
    assert e.value.code == 403


def test_cancel_also_stops_programs_it_started(tmp_path):
    """계산이 켠 프로그램(CalculiX)까지 꺼져야 한다. 손자 프로세스가 파일에 계속 쓰는지로 확인한다."""
    beat = tmp_path / "beat.txt"
    child = f"import time\nwhile True:\n    open({str(beat)!r}, 'a').write('x'); time.sleep(.05)"
    (tmp_path / "parent.py").write_text(f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {child!r}])",
                                        encoding="utf-8")
    flags = {} if sys.platform == "win32" else {"start_new_session": True}
    p = subprocess.Popen([sys.executable, str(tmp_path / "parent.py")], **flags)
    for _ in range(200):
        if beat.is_file() and beat.stat().st_size:
            break
        time.sleep(.05)
    server._kill_tree(p)
    p.wait(10)
    time.sleep(.3)
    size = beat.stat().st_size
    time.sleep(.6)
    assert size > 0 and beat.stat().st_size == size
