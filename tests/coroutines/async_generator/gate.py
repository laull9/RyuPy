"""独立隔离 async-generator 协议；不把原框架、事件循环或 CPython provider 计入通过。"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

FIXTURE = Path(__file__).resolve().parent
NAMES = ("protocol", "ag_resource", "cancel", "abandon")
GOLDEN = "fe51e408e5269381f4f7ae956719557856dd5280945f3351938329506ec46d34"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cli", "legacy", "python312", "python313", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--arm", choices=["jit", "directory", "onefile"], required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    cli = args.cli.resolve(strict=True)
    legacy = args.legacy.resolve(strict=True)
    receipt = {
        "arm": args.arm, "contract": "3.12.13", "scope": "protocol-only",
        "cli": sha(cli.read_bytes()), "legacy": sha(legacy.read_bytes()),
        "steps": [], "result": "running",
    }

    def save():
        (out / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")

    def run(label, argv, cwd, env=None, expected=0):
        print("running", label, flush=True)
        row = {"label": label, "phase": "running"}
        receipt["steps"].append(row)
        save()
        p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=1500)
        (out / (label + ".stdout")).write_bytes(p.stdout)
        (out / (label + ".stderr")).write_bytes(p.stderr)
        row.update(exit=p.returncode, stdout=sha(p.stdout), stderr=sha(p.stderr), phase="returned")
        save()
        require(p.returncode == expected, (label, p.returncode, p.stderr[-1000:]))
        return p

    save()
    require(receipt["cli"] != receipt["legacy"], "两臂 CLI 相同")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        src = tmp / "input"
        src.mkdir()
        for name in (*NAMES, "main"):
            shutil.copyfile(FIXTURE / (name + ".py"), src / (name + ".py"))
        receipt["sources"] = {p.name: sha(p.read_bytes()) for p in sorted(src.iterdir())}
        refs = {}
        for exe, version in [(args.python312, "3.12.13"), (args.python313, "3.13.3")]:
            version_check = run("version-" + version, [exe.absolute(), "-IBS", "-c",
                "import sys;print(sys.implementation.name,sys.version.split()[0])"], src)
            require(version_check.stdout == f"cpython {version}\n".encode(), version)
            p = run(version, [exe.absolute(), "-EBSs", "main.py"], src)
            require(not p.stderr, version)
            refs[version] = p.stdout
        expected = refs["3.12.13"]
        require(sha(expected) == GOLDEN, "3.12 合同发生变化")
        prefix = expected.removesuffix(b"pause\nTrue []\nbusy aclose(): asynchronous generator is already running\n")
        require(len(prefix.splitlines()) == 61 and refs["3.13.3"] == prefix + b"pause\nFalse ['clean']\nclosed\n",
                "3.13 非预期分歧或未观察到 op.close 差异")
        if args.arm == "jit":
            refused = run("legacy", [legacy, "--native", "protocol.py", "--mode", "jit",
                "-o", tmp / "legacy"], src, expected=1)
            require(not refused.stdout and b"E0100" in refused.stderr
                    and "异步生成器尚未接入".encode() in refused.stderr, "原协程门拒绝原因不符")
            # 不允许 Legacy 的生成器能力被显式实例入口、普通实例或实例方法借用。
            for label, entry, owner, body, reason in [
                ("entry-task", "owner.py", "__main__", b"async def task():\n    pass\n", "异步函数"),
                ("entry-stream", "owner.py", "__main__", b"async def stream():\n    yield 7\n", "异步函数"),
                ("module-stream", "using.py", "owner", b"async def stream():\n    yield 7\n", "异步函数"),
                ("method-stream", "using.py", "owner",
                 b"class Service:\n    async def stream(self):\n        yield 7\n", "异步生成器尚未接入"),
            ]:
                (src / "owner.py").write_bytes(body)
                (src / "using.py").write_bytes(b"import owner\n")
                refused = run(label, [cli, "--native", entry, "--instance-module", owner,
                    "--mode", "jit", "-o", tmp / label], src, expected=1)
                require(not refused.stdout and b"E0100" in refused.stderr and
                        reason.encode() in refused.stderr, "实例边界未按预期拒绝: " + label)
                (src / "using.py").unlink()
                (src / "owner.py").unlink()
            for label, code in [("return", b"async def f():\n    yield 1\n    return 2\n"),
                                ("delegate", b"async def f():\n    yield from []\n")]:
                (src / "bad.py").write_bytes(code)
                refused = run(label, [cli, "--native", "bad.py", "--mode", "jit",
                    "-o", tmp / label], src, expected=1)
                require(not refused.stdout and b"E0100" in refused.stderr and
                        "异步生成器不允许".encode() in refused.stderr, "非法控制流未按协议拒绝")
                (src / "bad.py").unlink()
        build = tmp / "product"
        if args.arm == "jit":
            flags = ["main.py", "--mode", "jit"]
        else:
            flags = ["build", "main.py", "--aot" if args.arm == "directory" else "--onefile"]
        run("build", [cli, "--native", *flags, "-o", build], src)
        product = {"jit": build, "directory": build / "main.dist",
                   "onefile": build / "main.onefile"}[args.arm]
        if args.arm == "directory":
            require((product / "internal/.ryupy-layout.json").is_file(), "非标准目录布局")
            manifest = product / "internal/ryupy-artifact.json"
            shutil.copyfile(manifest, out / "manifest.json")
            data = json.loads(manifest.read_bytes())
            require(len(data["modules"]) == 5 and {row["name"] for row in data["modules"]} ==
                    {"__main__", *NAMES}, "缺失已编译模块")
        moved = tmp / "搬迁 空格"
        product.rename(moved)
        shutil.rmtree(src)
        if build.exists():
            shutil.rmtree(build)
        require(not any(p.suffix in {".py", ".pyc"} or "cpython" in p.name.lower()
                        or "libpython" in p.name.lower() for p in moved.rglob("*")), "意外部署 Python")
        exe = moved / "main"
        receipt["product"] = sha(exe.read_bytes())
        work = tmp / "empty"
        work.mkdir()
        env = None
        if args.arm != "jit":
            libs = run("elf", ["readelf", "-d", exe], work)
            require(b"libpython" not in libs.stdout.lower(), "意外链接 Python")
            env = {"PATH": "/missing", "PYTHONHOME": "/missing", "PYTHONPATH": "/missing",
                   "LC_ALL": "C.UTF-8", "HOME": str(work)}
        p = run("moved", [exe], work, env)
        require(p.stdout == expected and not p.stderr, "真实双流不匹配")
    receipt["result"] = "passed"
    save()
    print(args.arm, "PASS", GOLDEN)


if __name__ == "__main__":
    main()
