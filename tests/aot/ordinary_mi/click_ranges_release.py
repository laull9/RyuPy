"""Click 8.1.7 七个原文类的 Linux x64 C3 差分；本切片不替代冻结的完整 Click 入口。"""
import ast
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))
from run_projects_onefile import ROOT, audit_sources, build, host_rid, load_inputs, relocate, sha256

NAMES = ["ParamType", "_NumberParamTypeBase", "_NumberRangeBase", "IntParamType",
         "IntRange", "FloatParamType", "FloatRange"]
PROBE = """print(IntRange.__bases__ == (_NumberRangeBase, IntParamType))
print(FloatRange.__bases__ == (_NumberRangeBase, FloatParamType))
print(IntRange.__mro__ == (IntRange, _NumberRangeBase, IntParamType, _NumberParamTypeBase, ParamType, object))
print(FloatRange.__mro__ == (FloatRange, _NumberRangeBase, FloatParamType, _NumberParamTypeBase, ParamType, object))
print(IntRange.__init__ is _NumberRangeBase.__init__, FloatRange.__init__ is _NumberRangeBase.__init__)
print(IntRange.convert is _NumberRangeBase.convert, FloatRange.convert is _NumberRangeBase.convert)
print(IntRange._number_class is int, FloatRange._number_class is float)
i = IntRange(1, 4, min_open=True, max_open=True, clamp=True)
f = FloatRange(-1.25, 3.5, clamp=True)
print(i.min, i.max, i.min_open, i.max_open, i.clamp, i._clamp(1, 1, True))
print(f.min, f.max, f.min_open, f.max_open, f.clamp, f._clamp(-1.25, 1, False))
try:
    FloatRange(0.5, 2.5, max_open=True, clamp=True)
except TypeError as ex:
    print('invalid', str(ex))
i = IntRange(1, 5, min_open=True, max_open=True, clamp=True)
f = FloatRange(-1.25, 3.5, clamp=True)
print(i.convert("0", None, None), i.convert("3", None, None), i.convert("7", None, None))
print(f.convert("-4", None, None), f.convert("2.125", None, None), f.convert("5.5", None, None))
print(i(None), i("4"), f("4"))
print(IntRange(1, 3).to_info_dict())
print(FloatRange(0.5, 8.5).to_info_dict())
"""


def run(argv, cwd, env):
    result = subprocess.run(argv, cwd=cwd, env=env, timeout=120, capture_output=True)
    if result.returncode:
        raise RuntimeError((argv, result.returncode, result.stdout[-1024:], result.stderr[-2048:]))
    return result.stdout, result.stderr


def oracle(store, inputs, env):
    _, rows = load_inputs(ROOT)
    [click] = [r for r in rows if r["id"] == "click" and r["version"] == "8.1.7"]
    sources, [path] = audit_sources(ROOT, store, [click])
    file = Path(path) / "click/types.py"
    data = file.read_bytes()
    assert hashlib.sha256(data).hexdigest() == "4d9bf3de12af073b5ff87a5ad9e9ce98fe1ece748f2f38a38e28396ffd173311"
    source = data.decode("utf-8")
    classes = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name in NAMES]
    assert [n.name for n in classes] == NAMES and not any(n.decorator_list for n in classes)
    parts = [ast.get_source_segment(source, node).encode("utf-8") for node in classes]
    assert all(part in data for part in parts)
    # 原前七行 import 和原类体字节。无 future、类型占位或手写替代方法。
    entry = inputs / "ranges.py"
    entry.write_bytes(b"".join(data.splitlines(keepends=True)[:7]) + b"\n" +
                      b"\n\n".join(parts) + b"\n\n" + PROBE.encode("utf-8"))
    full = inputs / "oracle.py"
    full.write_text(f"import sys\nsys.path.insert(0,{path!r})\nimport click.types\n"
                    f"assert click.types.__file__ == {str(file)!r}\n"
                    f"from click.types import {', '.join(NAMES)}\n" + PROBE, encoding="utf-8")
    expected = run([sys.executable, "-IBS", full], inputs, env)
    assert not expected[1] and hashlib.sha256(expected[0]).hexdigest() == (
        "99e7762ba5b068bb1e4e287b5cddf64a2914dad341b067e78dd2d05aaacb2298")
    assert run([sys.executable, "-IBS", entry], inputs, env) == expected
    assert audit_sources(ROOT, store, [click])[0] == sources
    print("CPython full import == seven-class slice", sha256(entry), flush=True)
    return entry, expected


def main(cli, store):
    assert host_rid() == "linux-x64" and sys.implementation.name == "cpython"
    assert ".".join(map(str, sys.version_info[:3])) == (TESTS / "pinned-python.txt").read_text().strip()
    identity = sha256(cli)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(prefix="ryupy-click-ranges-") as tmp:
        work = Path(tmp)
        inputs, evidence = work / "source", work / "evidence"
        inputs.mkdir()
        evidence.mkdir()
        entry, expected = oracle(store, inputs, env)
        digest = sha256(entry)
        jit = inputs / "jit"
        run([cli, "--native", "build", entry, "-o", jit], work, env)
        for pic in ("0", "1"):
            assert run([jit / entry.stem], work, dict(env, RYUPY_PIC=pic)) == expected
        row, executable = build(cli, entry, [], inputs / "aot", evidence, env)
        assert executable is not None and sha256(entry) == digest, row
        result, streams = relocate(executable, inputs, evidence)
        assert result["failure"] is None and result["exit"] == 0 and streams == expected, (result, streams)
        assert sha256(cli) == identity
        print("Click ranges slice: PIC 0/1 + relocated native OneFile passed", row, flush=True)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit("请使用启用断言的固定 CPython，参数：Release CLI 与源码仓库目录")
    main(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:]))
