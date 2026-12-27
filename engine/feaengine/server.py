"""Unity와 대화하는 작은 서버. 내 PC 안(127.0.0.1)에서만 열리고, 열쇠(token)가 맞아야 답한다.

GET  /health               엔진 상태, CalculiX 유무
GET  /materials            재료 목록
POST /models               {"path": "..."} -> 면 정보, 크기, 부피
GET  /models/{id}/preview  면을 고를 표면 (배열 파일)
POST /jobs                 해석 조건 JSON -> {"job": id}
GET  /jobs/{id}            상태, 진행률, 끝났으면 요약
GET  /jobs/{id}/result     결과 (배열 파일)
DELETE /jobs/{id}          취소
"""
import json
import os
import queue
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from . import __version__, ccx, materials


def _child(args):
    """형상 읽기와 계산은 별도 프로세스로 돌린다. 오류로 죽어도 서버는 살아 있고, 취소도 바로 된다."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(Path(__file__).resolve().parent.parent)] + [p for p in [env.get("PYTHONPATH")] if p])
    cmd = [sys.executable] + ([] if getattr(sys, "frozen", False) else ["-m", "feaengine"]) + args
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            env=env, encoding="utf-8", errors="replace", **flags)


def _kill_tree(p):
    """계산 프로세스와 그것이 켠 CalculiX까지 함께 끝낸다"""
    if p.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=10,
                           creationflags=0x08000000)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    if p.poll() is None:
        p.kill()


class Engine:
    def __init__(self, root=None):
        self.root = Path(root or tempfile.mkdtemp(prefix="fea_"))
        self.models, self.jobs, self.lock = {}, {}, threading.Lock()
        self.queue = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    def add_model(self, path):
        mid = secrets.token_hex(4)
        d = self.root / "models" / mid
        d.mkdir(parents=True)
        p = _child(["import", str(path), str(d)])
        out, err = p.communicate()
        info = _last_json(out)
        if p.returncode or not info or "error" in info:
            shutil.rmtree(d, ignore_errors=True)
            raise ValueError((info or {}).get("error") or "형상을 읽다가 멈췄습니다. " + err.strip()[-300:])
        info["id"] = mid
        self.models[mid] = d
        return info

    def add_job(self, spec):
        d = self.models.get(spec.get("model"))
        if not d:
            raise ValueError("먼저 모델 파일을 열어 주세요.")
        jid = secrets.token_hex(4)
        wd = self.root / "jobs" / jid
        wd.mkdir(parents=True)
        (wd / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        self.jobs[jid] = {"job": jid, "state": "waiting", "progress": 0.0, "message": "차례를 기다리는 중",
                          "_dir": wd, "_model": next(d.glob("model.*")), "_proc": None}
        self.queue.put(jid)
        return {"job": jid}

    def status(self, jid):
        with self.lock:
            return {k: v for k, v in self.jobs[jid].items() if not k.startswith("_")}

    def cancel(self, jid):
        with self.lock:
            j = self.jobs[jid]
            if j["state"] in ("waiting", "running"):
                j.update(state="cancelled", message="취소했습니다")
                if j["_proc"]:
                    _kill_tree(j["_proc"])

    def _worker(self):
        while True:                                 # 한 번에 하나씩만 계산한다
            j = self.jobs[self.queue.get()]
            with self.lock:
                if j["state"] != "waiting":
                    continue
                p = j["_proc"] = _child(["run", str(j["_model"]), str(j["_dir"])])
                j.update(state="running", message="시작하는 중")
            tail = []
            threading.Thread(target=lambda: tail.extend(p.stderr.readlines()), daemon=True).start()
            last = None
            for line in p.stdout:
                msg = _last_json(line)
                if msg is None:
                    continue
                last = msg
                if "progress" in msg:
                    with self.lock:
                        if j["state"] == "running":
                            j.update(progress=msg["progress"], message=msg["message"])
            p.wait()
            with self.lock:
                if j["state"] != "running":
                    continue
                if last and "summary" in last:
                    j.update(state="done", progress=1.0, message="완료", summary=last["summary"])
                else:
                    j.update(state="failed", message=(last or {}).get("error") or
                             "계산이 중간에 멈췄습니다. 메모리가 부족하면 메시를 거칠게 하세요. " + "".join(tail)[-300:])

    def close(self):
        for jid in list(self.jobs):
            self.cancel(jid)
        shutil.rmtree(self.root, ignore_errors=True)


def _last_json(text):
    for line in reversed((text or "").strip().splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                pass
    return None


def make_handler(engine, token):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, body, kind="application/json; charset=utf-8"):
            raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _route(self, verb):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""      # 거절할 때도 본문은 읽어 연결을 깨끗이 둔다
            if not secrets.compare_digest(self.headers.get("X-Fea-Token") or "", token):
                return self._send(403, {"error": "열쇠가 맞지 않습니다."})
            part = self.path.strip("/").split("/")
            try:
                body = json.loads(raw) if raw else {}
                if verb == "GET" and part == ["health"]:
                    return self._send(200, {"version": __version__, "ccx": ccx.find() or ""})
                if verb == "GET" and part == ["materials"]:
                    return self._send(200, {"materials": materials.load_all()})
                if verb == "POST" and part == ["models"]:
                    return self._send(200, engine.add_model(body.get("path", "")))
                if verb == "GET" and len(part) == 3 and part[0] == "models" and part[2] == "preview":
                    return self._send(200, (engine.models[part[1]] / "preview.bin").read_bytes(),
                                      "application/octet-stream")
                if verb == "POST" and part == ["jobs"]:
                    return self._send(200, engine.add_job(body))
                if len(part) >= 2 and part[0] == "jobs":
                    if verb == "GET" and len(part) == 2:
                        return self._send(200, engine.status(part[1]))
                    if verb == "GET" and part[2] == "result" and engine.jobs[part[1]]["state"] == "done":
                        return self._send(200, (engine.jobs[part[1]]["_dir"] / "result.bin").read_bytes(),
                                          "application/octet-stream")
                    if verb == "DELETE":
                        engine.cancel(part[1])
                        return self._send(200, engine.status(part[1]))
                self._send(404, {"error": "없는 주소입니다."})
            except KeyError:
                self._send(404, {"error": "모델이나 작업을 찾을 수 없습니다."})
            except ValueError as e:
                self._send(400, {"error": str(e)})
            except Exception as e:
                self._send(500, {"error": f"엔진 내부 오류: {type(e).__name__}: {e}"})

        def do_GET(self): self._route("GET")
        def do_POST(self): self._route("POST")
        def do_DELETE(self): self._route("DELETE")

    return Handler


def serve(port=0, token=None, watch_stdin=False):
    """준비되면 'FEA_READY 포트 열쇠'를 한 줄 출력한다. Unity가 꺼져 stdin이 닫히면 스스로 끝난다."""
    token = token or secrets.token_urlsafe(24)
    engine = Engine()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine, token))
    httpd.daemon_threads = True
    if watch_stdin:
        def wait():
            while sys.stdin.buffer.read(1):
                pass
            httpd.shutdown()
        threading.Thread(target=wait, daemon=True).start()
    print(f"FEA_READY {httpd.server_address[1]} {token}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        engine.close()
