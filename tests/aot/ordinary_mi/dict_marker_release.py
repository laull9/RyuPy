"""锁定 toml 真实 inline 字典、运行时重新选基与显式拒绝；不修改固定项目入口。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
sys.path.insert(0, str(TESTS))
from run_projects_onefile import audit_sources, build, load_inputs, relocate, ROOT, source_dirs

READY = ("positive", "stress", "recovery", "value_error_init")
REJECTED = b"NotImplementedError: lexical class factory does not support native dictionary provider"


def verify(cli, store, work, name):
    case = work / name
    inputs = case / "inputs"
    evidence = case / "evidence"
    inputs.mkdir(parents=True)
    evidence.mkdir()
    entry = inputs / (name + ".py")
    fixture = TESTS / "e2e/phase3/value_error_init.py" if name == "value_error_init" else HERE / "dict_marker_fixtures" / entry.name
    shutil.copyfile(fixture, entry)
    _, rows = load_inputs(ROOT)
    project = next(p for p in rows if p["id"] == "toml")
    paths = []
    if name not in ("stress", "value_error_init"):
        private_store = inputs / "sources"
        (private_store / "_dist").mkdir(parents=True)
        archive = "toml-0.10.2.tar.gz"
        shutil.copyfile(store / "_dist" / archive, private_store / "_dist" / archive)
        shutil.copytree(store / "toml-0.10.2", private_store / "toml-0.10.2")
        audit_sources(ROOT, private_store, [project])
        paths = source_dirs([project], private_store)
    env = {key: val for key, val in os.environ.items()
           if not key.startswith(("RYUPY_", "PYTHON"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    cp = subprocess.run([sys.executable, "-BS", entry], cwd=case, capture_output=True, timeout=60,
                        env=dict(env, PYTHONPATH=os.pathsep.join(paths)))
    row, exe = build(cli, entry, paths, inputs / "build", evidence, env)
    assert exe is not None, (name, row)
    result, streams = relocate(exe, inputs, evidence)
    assert result["failure"] is None, result
    if name in READY:
        assert cp.returncode == result["exit"] == 0 and not cp.stderr and streams == (cp.stdout, cp.stderr)
        if name == "stress":
            assert cp.stdout == b"512 130816 True True\n"
        print(name, "原生单文件与同轮 CPython 一致", flush=True)
    elif name in ("hook", "bad"):
        # CPython 会执行 PEP 560 钩子或按真正 metaclass 冲突处理；原生仅严格拒绝。
        if name == "hook":
            assert cp.returncode == 0 and cp.stdout == b"hook\npublished True\n" and not cp.stderr
        else:
            assert cp.returncode == 1 and not cp.stdout and b"TypeError: metaclass conflict" in cp.stderr
        assert result["exit"] == 1 and not streams[0] and streams[1].rstrip().endswith(REJECTED), streams
        print(name, "原生明确拒绝，不计为 CPython 等价", flush=True)
    else:
        # 堆栈格式可能不同，只比较未捕获的最终异常类型和消息。
        duplicate = b"TomlDecodeError: Duplicate keys! (line 1 column 1 char 0)"
        assert cp.returncode == result["exit"] == 1 and not cp.stdout and not streams[0]
        assert cp.stderr.splitlines()[-1:] == [b"toml.decoder." + duplicate], cp.stderr
        assert streams[1].splitlines()[-1:] in ([duplicate], [b"toml.decoder." + duplicate]), streams[1]
        print(name, "未捕获重复键的异常类型、消息与退出码一致", flush=True)


if __name__ == "__main__":
    if (not __debug__ or sys.platform != "linux" or len(sys.argv) != 3
            or sys.implementation.name != "cpython"
            or ".".join(map(str, sys.version_info[:3])) != (TESTS / "pinned-python.txt").read_text().strip()):
        raise SystemExit("用启用断言的 Linux 固定 CPython 指定 Release CLI 和固定项目源目录")
    cli, store = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    with tempfile.TemporaryDirectory(prefix="ryupy-dict-marker-") as tmp:
        for name in (*READY, "hook", "bad", "malformed"):
            verify(cli, store, Path(tmp), name)
