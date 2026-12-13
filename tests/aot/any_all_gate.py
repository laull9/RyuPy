"""两个独立的短路差分，不计入项目支持率；只验证持有迭代器和显式关闭，不假定临时对象回收时序。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
from benchlib.artifact import verified_managed, verified_native

# 锁定完整 CP 字节而非单独比退出码，防止两边同时删掉剩余项、读取次数或异常。
CASES = {
    "phase3/any_all_short_circuit.py": "1ad2fae11d23206d618d1f03c1f7af88f595a3e9962cd16bff2232311506c8de",
    "stdlib/abc_values_short_circuit.py": "a47f8236a8b3bf5b5f1b99ff894a0647879a4cc2dc5bd89026bad33111a6036b",
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(cmd, cwd, output, env=None):
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=1800)
    output.with_suffix(".stdout").write_bytes(result.stdout)
    output.with_suffix(".stderr").write_bytes(result.stderr)
    require(result.returncode == 0, (cmd, result.returncode, result.stderr[-1000:]))
    return result.stdout, result.stderr


def case(base, path, checksum, args):
    source = TESTS / "e2e" / path
    stem = source.stem
    proof = args.evidence / stem
    proof.mkdir()
    expected = run([sys.executable, "-IBS", source], base, proof / "cp")
    require(expected[0] and not expected[1] and digest(proof / "cp.stdout") == checksum, "CP contract drift")
    record = dict(source=digest(source), cp=digest(Path(sys.executable)), expected=checksum, mode=args.mode,
                  cli=digest(args.cli), runtime=digest(Path(os.environ["RYUPY_RUNTIME_DIR"]) / "RyuPy.Runtime.dll"))

    if args.mode == "jit":
        for pic in ("0", "1"):
            root = base / ("jit" + pic)
            root.mkdir()
            entry = root / source.name
            shutil.copyfile(source, entry)
            actual = run([args.cli, "--native", "run", entry], root, proof / ("jit" + pic),
                         dict(os.environ, RYUPY_PIC=pic))
            require(actual == expected, ("JIT mismatch", stem, pic))
            dll = verified_managed(root / "__pycache__" / stem, stem)
            require(digest(dll.parent / "RyuPy.Runtime.dll") == record["runtime"], "JIT runtime drift")
            record["pe" + pic] = digest(dll)
    else:
        root = base / "input"
        root.mkdir()
        entry = root / source.name
        shutil.copyfile(source, entry)
        build = root / "build"
        _, stderr = run([args.cli, "--native", "build", entry, "--onefile", "-o", build], root, proof / "build")
        product = verified_native(build, SimpleNamespace(name=stem), stderr, mode="onefile")
        managed, = [Path(line.split("：", 1)[1]) for line in stderr.decode().splitlines()
                    if line.startswith("CIL 中间产物：")]
        require(managed.resolve().is_relative_to(build.resolve()) and managed.name == stem + ".dll"
                and not managed.is_symlink() and digest(managed.parent / "RyuPy.Runtime.dll") == record["runtime"],
                "AOT input drift")
        record["pe"] = digest(managed)
        moved = base / ("搬迁 " + stem)
        shutil.copy2(product, moved)
        record["onefile"] = digest(moved)
        shutil.rmtree(root)
        require(list(base.iterdir()) == [moved], "source or build still present")
        actual = run([moved], base, proof / "onefile",
                     {"PATH": "", "HOME": str(base), "TMPDIR": str(base), "LC_ALL": "C.UTF-8"})
        require(actual == expected, ("OneFile mismatch", stem))
        # 独立 glibc 观察，不把没有动态加载 libpython 当作完整静态闭包证明。
        loader = runpy.run_path(str(TESTS / "aot/ordinary_mi/view_gate.py"))["verify_clean_loader"]
        (proof / "loader.log").write_bytes(loader(moved, expected))
    (proof / "result.json").write_text(json.dumps(record, indent=2))
    print(stem, json.dumps(record), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("jit", "onefile"))
    parser.add_argument("--evidence", required=True, type=Path)
    options = parser.parse_args()
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)
            and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    options.cli = options.cli.resolve(strict=True)
    options.evidence.mkdir(parents=True, exist_ok=False)
    for fixture, sha in CASES.items():
        with tempfile.TemporaryDirectory() as directory:
            case(Path(directory), fixture, sha, options)
