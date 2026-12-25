"""명령줄 입구
  python -m feaengine solve 모델.step 조건.json    Unity 없이 해석 (결과는 result.json, result.bin)
  python -m feaengine faces 모델.step              면 번호 목록 보기
  python -m feaengine serve                        서버 실행 (Unity가 자동으로 부름)
  python -m feaengine verify                       검증 문제 실행
import, run은 서버가 안에서 쓰는 명령이다.
"""
import json
import sys
import tempfile
from pathlib import Path
from . import FeaError


def out(d):
    print(json.dumps(d, ensure_ascii=False), flush=True)


def cmd_import(path, workdir):
    from . import binfile, mesh
    f = mesh.import_copy(path, workdir)
    with mesh.session():
        mesh.load_shape(f)
        p = mesh.preview()
    raw = binfile.pack({"xyz": p["xyz"], "tris": p["tris"], "tri_face": p["tri_face"], "lines": p["lines"]})
    (Path(workdir) / "preview.bin").write_bytes(raw)
    return {"name": Path(path).name, "faces": p["faces"], "bbox": p["bbox"], "volume": p["volume"]}


def cmd_run(model, workdir):
    from .analysis import run
    wd = Path(workdir)
    spec = json.loads((wd / "spec.json").read_text(encoding="utf-8"))
    summary, raw = run(model, spec, wd, lambda p, t: out({"progress": round(p, 3), "message": t}))
    (wd / "result.bin").write_bytes(raw)
    return {"summary": summary}


def cmd_solve(path, spec_file):
    from .analysis import run
    from .mesh import import_copy
    spec = json.loads(Path(spec_file).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as wd:
        summary, raw = run(import_copy(path, wd), spec, wd,
                           lambda p, t: print(f"{p:4.0%} {t}", file=sys.stderr, flush=True))
    Path("result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    Path("result.bin").write_bytes(raw)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    a = sys.argv[1:]
    try:
        if a[:1] == ["import"]:
            out(cmd_import(a[1], a[2]))
        elif a[:1] == ["run"]:
            out(cmd_run(a[1], a[2]))
        elif a[:1] == ["serve"]:
            from .server import serve
            port = int(a[a.index("--port") + 1]) if "--port" in a else 0
            serve(port, watch_stdin="--watch-stdin" in a)
        elif a[:1] == ["solve"] and len(a) == 3:
            cmd_solve(a[1], a[2])
        elif a[:1] == ["faces"] and len(a) == 2:
            with tempfile.TemporaryDirectory() as wd:
                r = cmd_import(a[1], wd)
            for f in r["faces"]:
                print(f"{f['id']:4}  {f['kind']}  면적 {f['area']:9.1f} mm2  중심 "
                      + ", ".join(f"{c:.1f}" for c in f["center"]))
        elif a[:1] == ["verify"]:
            from .verify import main as v
            sys.exit(v())
        else:
            print(__doc__)
    except FeaError as e:
        out({"error": str(e)}) if a[0] in ("import", "run") else print("오류:", e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
