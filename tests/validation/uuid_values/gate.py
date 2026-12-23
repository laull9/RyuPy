"""Linux 显式 UUID 值协议：逐产品差分和拒绝项，不代表真实项目通过。"""
import argparse
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
sys.path.insert(0, str(TESTS / "cpython"))
from onefile_support import audit_onefile_output
from support import built_product, check_generated_entry

FLAG = "RYUPY_TEST_UUID_VALUES"
MODES = {"jit": [], "standalone": ["--aot"], "onefile": ["--onefile"]}
NEGATIVE = b"""absent SafeUUID
absent uuid1
absent uuid3
absent uuid5
absent getnode
unsupported is_safe
unsupported is_safe property
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source():
    # 以仓库固定版本为准，按完整行截取两个方法；不把片段误当完整 ORM。
    schema = TESTS / "fixtures/projects/fastapi-restful/schemas/player_schema.py"
    raw = schema.read_bytes()
    assert sha(raw) == "d082d64e87473d65bc4f8885f3d2e9a9dd8a2492fef24b4148727b41e45a28cc"
    module = ast.parse(raw)
    lines = raw.decode().splitlines(keepends=True)
    cls, = [n for n in module.body if isinstance(n, ast.ClassDef) and n.name == "HyphenatedUUID"]
    imports = [n for n in module.body if isinstance(n, ast.ImportFrom) and n.module in ("typing", "uuid")]
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef)]
    assert [n.name for n in methods] == ["process_bind_param", "process_result_value"]
    assert len(imports) == 2
    original = [textwrap.dedent("".join(lines[n.lineno-1:n.end_lineno])) for n in imports + methods]
    return "\n".join([(HERE / "facts.py").read_text(), *original, (HERE / "fragment.py").read_text()])


def run(args, cwd, env, *, allow_failure=False, timeout=60):
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    if not allow_failure and proc.returncode != 0:
        raise RuntimeError((args, proc.returncode, proc.stderr[-3000:]))
    return proc


def one(args, mode, work):
    env = os.environ.copy()
    env.pop(FLAG, None)
    assert "RYUPY_RUNTIME_DIR" not in env
    if args.developer_runtime:
        env["RYUPY_RUNTIME_DIR"] = str(args.developer_runtime.resolve())
    moved = work / "移动 目录"
    with tempfile.TemporaryDirectory(dir=work) as build:
        root = Path(build)
        script = root / "entry.py"
        script.write_text(source(), encoding="utf-8")
        source_digest = sha(script.read_bytes())
        oracle = run([sys.executable, "-IBS", script], root, env)
        assert not oracle.stderr and b"random format 128\n" in oracle.stdout
        output = root / "out"
        result = run([args.cli.resolve(), "--native", "build", script, "-o", output, *MODES[mode]],
                     root, env, timeout=1800)
        if mode == "onefile":
            path = audit_onefile_output(output, "entry")
            check_generated_entry(result.stderr, path)
        else:
            path = built_product(result.stderr, output, "entry", mode).entry
        assert not path.is_symlink() and path.name == "entry"
        shutil.move(path.parent, moved)
    assert not script.exists() and not output.exists()
    entry = moved / "entry"
    assert entry.read_bytes()[:4] == b"\x7fELF"
    for p in moved.rglob("*"):
        assert not p.is_symlink() and p.suffix not in {".py", ".pyc"} and "python" not in p.name.lower(), p
        if mode != "jit":
            assert p.suffix.lower() != ".dll", p
    empty = work / "无源码"
    empty.mkdir()
    child = {"HOME": str(work), "TMPDIR": str(work), "LANG": "C.UTF-8", "PATH": "",
             "PYTHONHOME": "/missing", "PYTHONPATH": "/absent"}
    if mode == "jit":
        child["DOTNET_ROOT"] = env["DOTNET_ROOT"]
    active = dict(child, **{FLAG: "1"})
    # 默认构建只带环境开关；实验构建先不带环境开关，再运行原文件。
    denied = run([entry], empty, active if args.control else child, allow_failure=True)
    assert denied.returncode == 1 and not denied.stdout, (denied.returncode, denied.stdout[:100], denied.stderr)
    assert b"ModuleNotFoundError: No module named 'uuid'" in denied.stderr, denied.stderr
    summary = dict(mode=mode, profile="control" if args.control else "experimental",
                   runtime="developer" if args.developer_runtime else "embedded",
                   cli=sha(args.cli.read_bytes()), image=sha(entry.read_bytes()), oracle=sha(oracle.stdout),
                   source=source_digest, rejected=True)
    if mode == "jit":
        summary["runtime_dll"] = sha((moved / "internal/RyuPy.Runtime.dll").read_bytes())
    if not args.control:
        check = run([entry, "--unsupported"], empty, active)
        assert not check.stderr and check.stdout == NEGATIVE, (check.stdout, check.stderr)
        actual = run([entry], empty, active)
        assert not actual.stderr, actual.stderr
        if actual.stdout != oracle.stdout:
            raise AssertionError("\n".join(difflib.unified_diff(
                oracle.stdout.decode().splitlines(), actual.stdout.decode().splitlines(), "CP", "native")))
        summary.update(actual=sha(actual.stdout), unsupported=sha(check.stdout))
    print(json.dumps(summary, sort_keys=True), flush=True)


def main():
    if not __debug__ or sys.version_info[:3] != (3, 12, 13) or sys.implementation.name != "cpython":
        raise RuntimeError("必须使用未优化的 CPython 3.12.13")
    parser = argparse.ArgumentParser()
    parser.add_argument("cli", type=Path)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("--developer-runtime", type=Path, help="仅限本机明示覆盖，不作 CI 证据")
    parser.add_argument("--mode", choices=MODES)
    args = parser.parse_args()
    modes = [args.mode] if args.mode else (["jit"] if args.control else MODES)
    for mode in modes:
        with tempfile.TemporaryDirectory(prefix="uuid-values-") as work:
            one(args, mode, Path(work))


if __name__ == "__main__":
    main()
