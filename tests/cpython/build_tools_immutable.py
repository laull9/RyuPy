#!/usr/bin/env python3
"""在一次性 Linux PBS 中实跑构建工具安装，验证输入不变；不要求运行时产品或网络。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HELPER = Path(__file__).resolve().parents[2] / "crates/ryupy-driver/src/cpython_build_tools.py"
WHEEL = "packaging-25.0-py3-none-any.whl"
SHA = "29572ef2b1f17581046b3a2227d5c611fb25ec70ca1ba8554b24b0e69331a484"

# 使用运行构建工具的同一个解释器生成有效但过期的字节码，另保留冷缺失。
PREPARE = """
import importlib.util, pathlib, py_compile, sys
root = pathlib.Path(sys.argv[1])
assert pathlib.Path(sys.prefix) == root
import sysconfig
source = pathlib.Path(sysconfig.get_path("purelib")) / "pip/__init__.py"
assert source.resolve().is_relative_to(root)
old = pathlib.Path(importlib.util.cache_from_source(str(source)))
cold = pathlib.Path(importlib.util.cache_from_source(str(source.with_name('__main__.py'))))
assert old.resolve().is_relative_to(root) and cold.resolve().is_relative_to(root)
cold.unlink(missing_ok=True)
stale = pathlib.Path('stale.py')
stale.write_text("raise AssertionError('stale pyc')", encoding='ascii')
assert stale.stat().st_size != source.stat().st_size
py_compile.compile(str(stale), cfile=str(old), dfile=str(source), doraise=True,
                   invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
print(old.relative_to(root))
print(cold.relative_to(root))
"""

# 仅观察调用参数，不替换 subprocess、pip、安装器或 wheel。
PROBE = """
import json
calls = []
def observe(event, args):
    if event == 'subprocess.Popen':
        calls.append(args[1])
sys.addaudithook(observe)
path = prepare_build_tools(sys.argv[1])
assert path == prepare_build_tools(sys.argv[1])
print(json.dumps([path, calls]))
"""

IMPORT = """
from pathlib import Path
import sys
target = Path(sys.argv[1])
sys.path.insert(0, str(target))
import packaging
from packaging.requirements import Requirement
assert Path(packaging.__file__).resolve() == target / 'packaging/__init__.py'
assert packaging.__version__ == '25.0' and '1.4.4' in Requirement('duckdb>=1.4').specifier
"""


def snapshot(root):
    return {str(p.relative_to(root)): (p.lstat().st_mode, os.readlink(p) if p.is_symlink()
            else hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
            for p in sorted(root.rglob("*"))}


def check(args, work):
    exe = args.python.resolve(strict=True)
    base = exe.parent.parent
    assert exe.parent.name == "bin" and (base / "BUILD").is_file() and not work.is_relative_to(base)
    pristine = snapshot(base)
    wheel = work / WHEEL
    shutil.copyfile(args.wheel, wheel)
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == SHA
    clone = work / "private"
    shutil.copytree(base, clone, symlinks=True)
    private = clone / exe.relative_to(base)
    # pip --isolated 仍读取 site 配置，只允许唯一受哈希保护的本地 wheel。
    with (clone / "pip.conf").open("x") as f:
        f.write("[global]\nno-index = true\nno-cache-dir = true\nfind-links = " + work.as_uri() + "\n")
    env = dict(PATH=os.environ["PATH"], HOME=str(work), TMPDIR=str(work), LC_ALL="C.UTF-8",
               SOURCE_DATE_EPOCH="1704067200", PYTHONDONTWRITEBYTECODE="1")

    def isolated(code, *argv):
        return subprocess.check_output([private, "-I", "-X", "utf8", "-S", "-B", "-c", code, *argv],
                                       cwd=work, env=env, text=True, timeout=360)

    old, cold = isolated(PREPARE, clone).splitlines()
    before = snapshot(clone)
    assert old in before and cold not in before
    cache = work / "tool cache"
    target, calls = json.loads(isolated(HELPER.read_text(encoding="utf-8") + "\n" + PROBE, cache))
    after = snapshot(clone)
    delta = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    assert not delta, (len(delta), delta[:4], before.get(old), after.get(old), after.get(cold))
    command, = calls
    assert command[0] == str(private) and command[command.index("-m") + 1] == "pip"
    assert {"-I", "-B"} <= set(command[:command.index("-m")]) and "--isolated" in command
    assert Path(target) == cache / "build-tools/packaging-25.0"

    def verify(dest):
        with zipfile.ZipFile(wheel) as z:
            for name in z.namelist():
                if name.startswith("packaging/") and not name.endswith("/"):
                    assert (dest / name).read_bytes() == z.read(name), name
        isolated(IMPORT, dest)

    verify(Path(target))
    assert snapshot(clone) == before
    # 同一个 pip、同一 wheel 和冷目标，只撤下 -B。必须既覆盖旧文件，又产生新文件。
    command.remove("-B")
    negative = work / "negative"
    command[command.index("--target") + 1] = str(negative)
    subprocess.run(command, check=True, env=env, cwd=work, timeout=300)
    changed = snapshot(clone)
    assert changed[old] != before[old] and cold in changed
    verify(negative)
    assert snapshot(base) == pristine and hashlib.sha256(wheel.read_bytes()).hexdigest() == SHA
    print(exe.name, "wheel", SHA, "cold+hit 1 installer; changed 0; without -B:",
          old, before[old][1], "->", changed[old][1], cold, changed[cold][1])


if __name__ == "__main__":
    if not __debug__ or sys.platform != "linux":
        raise SystemExit("需要 Linux、启用断言和可复制的 PBS 解释器")
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    with tempfile.TemporaryDirectory(prefix="pip shield ") as tmp:
        check(parser.parse_args(), Path(tmp).resolve())
