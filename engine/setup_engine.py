"""엔진 설치: 전용 Python 환경(.venv)을 만들고, 필요한 패키지를 받고, 검증 문제를 돌린다.
처음 한 번만 실행하면 된다. 약 300MB를 내려받는다."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOW, HIGH = (3, 10), (3, 14)


# 버전이 맞고, 64비트이고, 실험용(GIL 없는 't' 버전)이 아닌지 확인하는 짧은 코드
CHECK = ("import sys, struct, sysconfig; "
         f"sys.exit(not ({LOW} <= sys.version_info[:2] <= {HIGH} and struct.calcsize('P') == 8 "
         "and not sysconfig.get_config_var('Py_GIL_DISABLED')))")


def usable(python):
    try:
        return subprocess.run([str(python), "-c", CHECK], capture_output=True).returncode == 0
    except OSError:
        return False


def find_python():
    """쓸 수 있는 Python을 찾는다. 'py'가 실험용 버전을 고르는 PC가 있어서 같은 폴더의 일반 버전도 본다."""
    found = [sys.executable, Path(sys.base_prefix) / "python.exe"]
    if shutil.which("py"):
        for minor in range(HIGH[1], LOW[1] - 1, -1):
            r = subprocess.run(["py", f"-3.{minor}", "-c", "import sys; print(sys.executable)"],
                               capture_output=True, text=True)
            if r.returncode == 0:
                found += [r.stdout.strip(), Path(r.stdout.strip()).with_name("python.exe")]
    for p in found:
        if usable(p):
            return str(p)
    sys.exit("쓸 수 있는 Python을 찾지 못했습니다. python.org에서 3.10 ~ 3.14 (64비트)를 설치하고 다시 실행하세요.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    os.chdir(HERE)
    py = HERE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not usable(py):                      # 없거나, 전에 잘못 만들어졌으면 새로 만든다
        base = find_python()
        print(f"1/3 전용 Python 환경을 만드는 중 ({base})", flush=True)
        subprocess.check_call([base, "-m", "venv", "--clear", ".venv"])
    # 소스 코드를 직접 컴파일하지 않고 완성된 패키지만 받는다
    pip = [str(py), "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:"]
    print("2/3 패키지를 받는 중 (약 300MB)", flush=True)
    if subprocess.run(pip + ["-r", "requirements.txt"]).returncode:
        print("빠른 솔버를 설치하지 못해 기본 솔버만 설치합니다. 계산은 되지만 느립니다.", flush=True)
        subprocess.check_call(pip + ["gmsh", "numpy", "scipy"])
    print("3/3 검증 문제를 푸는 중", flush=True)
    env = dict(os.environ, PYTHONUTF8="1")
    if subprocess.run([str(py), "-m", "feaengine", "verify"], env=env).returncode:
        sys.exit("검증에 실패했습니다. 위 내용을 확인하세요.")
    print("\n설치가 끝났습니다. Unity에서 unity 폴더를 열고 Play를 누르세요.")


if __name__ == "__main__":
    main()
