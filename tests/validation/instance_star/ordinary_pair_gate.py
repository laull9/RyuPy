"""独立双实例：正反差分与搬迁目录程序；只在显式 Linux 验收机运行，不从结果猜授权。"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent

def execute(argv, cwd, env=None):
    p = subprocess.run([str(x) for x in argv], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    return p.returncode, p.stdout, p.stderr

def checked(actual, expected):
    if actual != expected:
        raise AssertionError((actual, expected))

def digest(b):
    return hashlib.sha256(b).hexdigest()

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cli", type=Path)
    ap.add_argument("cp39", type=Path)
    ap.add_argument("cp312", type=Path)
    ap.add_argument("--aot", action="store_true")
    args = ap.parse_args()
    cli = args.cli.resolve()
    for f, owner, source in (("pair","consumer","exports"), ("pair_cold","mirror","palette")):
        with tempfile.TemporaryDirectory(prefix="ryupy-ordinary-star-") as tmp:
            root = Path(tmp)
            src = root / "src"
            shutil.copytree(HERE / f, src, ignore=shutil.ignore_patterns("__pycache__"))
            cp = [execute([exe, "-BS", src/"main.py"], root) for exe in (args.cp39, args.cp312)]
            checked(cp[0], cp[1])
            assert cp[0][0] == 0 and cp[0][1] and cp[0][2] == b"", cp
            flags = ["--native", "--instance-module", owner, "--instance-module", source]
            old = execute([cli, *flags, "run", src/"main.py"], root)
            assert old[0] != 0 and b"E0100" in old[2], old
            use = [cli, "--experimental-ordinary-star", *flags]
            checked(execute([*use, "run", src/"main.py"], root), cp[0])
            print(f, "JIT", digest(cp[0][1]), flush=True)
            if not args.aot:
                continue
            build = root / "build"
            res = execute([*use, "build", src/"main.py", "--aot", "--resources", src/"resources.json","-o",build],root)
            assert res[0] == 0, res
            assert list(build.rglob("*.ilc.rsp")), "未实际调用 ILC"
            release = build / "main.dist"
            for fn in release.rglob("*"):
                assert not (fn.is_file() and (fn.suffix in {".py",".pyc"} or "libpython" in fn.name.lower()))
            relocated = root / "搬迁后的发布目录"
            shutil.move(str(release), relocated)
            shutil.rmtree(build)
            shutil.rmtree(src)
            clean = root / "empty"
            clean.mkdir()
            env = {"PATH":"", "HOME":str(clean), "TMPDIR":str(clean), "LC_ALL":"C.UTF-8", "DOTNET_ROOT":"/invalid",
                   "PYTHONPATH":"/invalid", "PYTHONHOME":"/invalid", "LD_DEBUG":"files", "LD_DEBUG_OUTPUT":str(root/"receipt")}
            exe = relocated / "main"
            checked(execute([exe], clean, env), cp[0])
            records = b"".join(r.read_bytes().lower() for r in root.glob("receipt.*"))
            assert b"transferring control:" in records and not any(s in records for s in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr"))
            print(f, "AOT", digest(exe.read_bytes()), digest(cp[0][1]), flush=True)

if __name__ == "__main__":
    main()
