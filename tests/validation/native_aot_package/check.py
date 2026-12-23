"""Linux 原生单包真实发布。每种布局独立建树、删除全部源码与构建，再从移动后位置运行。"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def invoke(args, cwd, env=None):
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=600)
    if result.returncode:
        raise RuntimeError((args, result.returncode, result.stdout[-1600:], result.stderr[-2200:]))
    return result.stdout, result.stderr


def verify_binary(moved, layout):
    exe = moved / "main"
    paths = list(moved.rglob("*"))
    if any(p.is_symlink() or p.suffix.lower() in (".py", ".pyc", ".pyo")
           or "libpython" in p.name.lower() for p in paths):
        raise AssertionError("发现链接或 Python 运行时/源码文件")
    if layout == "--onefile" and paths != [exe]:
        raise AssertionError("单文件发布残留其他文件")
    with exe.open("rb") as stream:
        header = stream.read(20)
    if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\0":
        raise AssertionError("产物不是 x86-64 ELF")
    return exe


def receipt(pair):
    return {"exit": 0, "stdout_hex": pair[0].hex(), "stderr_hex": pair[1].hex()}


def test(cli, layout):
    with TemporaryDirectory(prefix="ryupy-package-evidence-") as folder:
        root = Path(folder)
        moved = root / "发行 移位"
        with TemporaryDirectory(dir=root) as build:
            work = Path(build)
            src = work / "app"
            pkg = src / "invoice"
            pkg.mkdir(parents=True)
            (pkg / "__init__.py").write_text(
                "from . import rates\nrate = rates.default_rate\n"
                "def total(count):\n    return rate * count + rates.fixed_cost\n", encoding="utf-8"
            )
            (pkg / "rates.py").write_text("default_rate = 25\nfixed_cost = 3\n", encoding="utf-8")
            (src / "main.py").write_text(
                "import invoice\nprint(invoice.__name__, invoice.__package__)\n"
                "print(invoice.total(4), invoice.total(7))\nprint(invoice.rate)\n"
                "print(invoice.__file__.endswith('/invoice/__init__.py'))\n"
                "print(invoice.rates.__file__.endswith('/invoice/rates.py'))\n", encoding="utf-8"
            )
            modules = [{"module": name, "files": []} for name in ("invoice", "invoice.rates")]
            (src / "resources.json").write_text(json.dumps({"schema_version": 1, "modules": modules}), encoding="utf-8")
            oracle = invoke([sys.executable, "-EBS", "main.py"], src)
            if not oracle[0] or oracle[1]:
                raise AssertionError(oracle)
            print("CP", sys.version.split()[0], oracle, flush=True)
            if cli is None:
                return
            out = work / "dist"
            invoke([cli, "--native", "--native-aot-package", "--instance-module", "invoice",
                    "build", "main.py", "--resources", "resources.json", layout, "-o", out], src)
            published = out / ("main.dist" if layout == "--aot" else "main.onefile")
            shutil.copytree(published, moved, symlinks=True)
        if work.exists() or out.exists() or src.exists():
            raise AssertionError("构建或源码输入未删除")
        exe = verify_binary(moved, layout)
        tmp = root / "temp"
        tmp.mkdir()
        env = {"PATH": "", "PYTHONPATH": "/no/python", "PYTHONHOME": "/no/python", "HOME": str(root),
               "TMPDIR": str(tmp), "LANG": "C.UTF-8"}
        checks = []
        for _ in range(3):
            got = invoke([exe], root, env)
            if got != oracle:
                raise AssertionError((got, oracle))
            checks.append(receipt(got))
        print(json.dumps({
            "fixture": "synthetic-invoice", "layout": layout,
            "oracle": receipt(oracle), "relocated": checks,
            "exe_size": exe.stat().st_size, "exe_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
            "work_removed": not work.exists(), "python_home": env["PYTHONHOME"], "python_path": env["PYTHONPATH"], "empty_path": not env["PATH"],
            "files": sorted(str(p.relative_to(moved)) for p in moved.rglob("*") if p.is_file()),
        }, sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cli", type=Path, nargs="?")
    parser.add_argument("--oracle-only", action="store_true")
    parser.add_argument("--layout", choices=["aot", "onefile", "both"], default="both")
    args = parser.parse_args()
    if args.oracle_only:
        if args.cli is not None:
            parser.error("oracle-only 不接受 CLI")
        test(None, None)
        sys.exit(0)
    if args.cli is None:
        parser.error("需要真实 CLI")
    for mode in ("aot", "onefile"):
        if args.layout in ("both", mode):
            test(args.cli.resolve(strict=True), "--" + mode)
