"""仅显式原生实例；不代表默认模式、完整 globals 或第三方项目通过。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback

SUBJECT = """import sys
import keeper
import subject as inside
assert inside is sys.modules[__name__]
first = 1
second = 2
first = 3
keeper.seen.append(sys.modules[__name__])
if len(keeper.seen) == 1:
    raise RuntimeError('retry')
finished = True
"""
ENTRY = """import sys
import keeper
try:
    import subject
except RuntimeError as exc:
    assert str(exc) == 'retry'
else:
    raise AssertionError('first import did not fail')
assert 'subject' not in sys.modules
previous = keeper.seen[0]
assert previous.inside is previous
old = previous.__dict__
print(list(old))
import subject
body = subject.__dict__
assert subject.inside is subject
assert subject is keeper.seen[1] and subject is not previous and old is not body
print(list(body))
body['first'] = 4
print(list(body))
assert subject.first == 4 and previous.first == 3
del body['first']
body['first'] = 5
assert subject.first == 5 and previous.first == 3
print(list(body))
print(list(old))
"""


# 普通实例 AOT 首切要求至少一个动态 def。独立变体实际调用该函数，
# 不覆盖原来的无函数用例；原用例还必须保留 NoFunction 诊断。
FUNCTION = SUBJECT.replace("first = 1", """def first_attempt():
    return len(keeper.seen) == 1
first = 1""").replace("if len(keeper.seen) == 1:", "if first_attempt():")


def output(package, function, old=False):
    if old:
        prefix = ["__name__", "__package__", "__file__", "__doc__", "__builtins__",
                  "__spec__", "__loader__", "__cached__"] + (["__path__"] if package else [])
    else:
        prefix = ["__name__", "__doc__", "__package__", "__loader__", "__spec__"]
        prefix += (["__path__"] if package else []) + ["__file__", "__cached__", "__builtins__"]
    keys = prefix + ["sys", "keeper", "inside"] + (["first_attempt"] if function else [])
    failed = keys + ["first", "second"]
    complete = failed + ["finished"]
    moved = keys + ["second", "finished", "first"]
    return "".join(str(row) + "\n" for row in (failed, complete, complete, moved, failed)).encode()


def invoke(args, work, env=None, reject=None):
    p = subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=900)
    if reject:
        if p.returncode != 1 or reject.encode() not in p.stderr:
            raise RuntimeError((args, p.returncode, p.stdout[-900:], p.stderr[-2000:]))
        print("拒绝", reject, p.stderr.decode(errors="replace")[-1000:])
    elif p.returncode or p.stderr and env is not None:
        raise RuntimeError((args, p.returncode, p.stdout[-900:], p.stderr[-2000:]))
    return p


def prepare(work, names):
    data = {"schema_version": 1, "modules": [{"module": n, "files": []} for n in names]}
    (work / "resources.json").write_text(json.dumps(data))


def compare(case, observed, oracle, old, mode):
    print(case, mode, "stdout", observed, flush=True)
    if oracle == old or observed != (old if mode == "before" else oracle):
        raise AssertionError((case, mode, observed, oracle, old))


def test(mode, cli, case, package, function, layout):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        moved = root / "发行 移位"
        with TemporaryDirectory(dir=root) as path:
            work = Path(path)
            module = work / ("subject/__init__.py" if package else "subject.py")
            module.parent.mkdir(exist_ok=True)
            module.write_text(FUNCTION if function else SUBJECT)
            (work / "keeper.py").write_text("seen = []\n")
            (work / "main.py").write_text(ENTRY)
            cp = invoke([sys.executable, "-EBS", "main.py"], work)
            if cp.stderr or cp.stdout != output(package, function):
                raise AssertionError((cp.stderr, cp.stdout))
            print(case, "CP", cp.stdout, flush=True)
            if cli is None:
                return
            base = [cli, "--native", "--instance-module", "subject"]
            old = output(package, function, old=True)
            if layout is None:
                got = invoke(base + ["run", "main.py"], work)
                if got.stderr:
                    raise RuntimeError(got.stderr)
                compare(case, got.stdout, cp.stdout, old, mode)
                return
            prepare(work, ["subject", "keeper"])
            out = work / "out"
            invoke(base + ["build", "main.py", "--resources", "resources.json", layout, "-o", out], work)
            dist = out / ("main.dist" if layout == "--aot" else "main.onefile")
            shutil.copytree(dist, moved, symlinks=True)
        if work.exists() or out.exists() or module.exists():
            raise RuntimeError("源码或构建目录未清除")
        exe = moved / "main"
        paths = list(moved.rglob("*"))
        if layout == "--onefile" and paths != [exe]:
            raise RuntimeError("单文件布局残留")
        for p in paths:
            if p.is_symlink() or p.suffix.lower() in (".py", ".pyc", ".pyo") or "libpython" in p.name.lower():
                raise RuntimeError(p)
        image = exe.read_bytes()
        if image[:6] != b"\x7fELF\x02\x01" or image[18:20] != b"\x3e\x00":
            raise RuntimeError("非 Linux x64 原生文件")
        print(case, "SHA256", sha256(image).hexdigest())
        scratch = root / "cache"
        scratch.mkdir()
        env = {"PATH": "", "HOME": tmp, "LANG": "C.UTF-8", "TMPDIR": str(scratch),
               "PYTHONHOME": "/no/python", "PYTHONPATH": "/no/python"}
        for _ in range(2):
            compare(case, invoke([exe], root, env).stdout, cp.stdout, old, mode)


def guard(cli, package):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        args = [cli, "--native", "--instance-module", "subject"]
        if package:
            # 现有显式包 AOT 允许直接输出 __name__，但不允许读取 __dict__。
            (work / "subject").mkdir()
            (work / "subject/__init__.py").write_text("def current():\n    return 1\n")
            (work / "main.py").write_text("import subject\nprint(subject.__dict__)\n")
            prepare(work, ["subject"])
            args += ["--native-aot-package"]
            why = "模块 __main__ 仅允许图内静态导入、普通函数与简单值操作"
        else:
            (work / "subject.py").write_text(SUBJECT)
            (work / "keeper.py").write_text("seen = []\n")
            (work / "main.py").write_text(ENTRY)
            prepare(work, ["subject", "keeper"])
            why = "NoFunction"
        out = work / "out"
        invoke(args + ["build", "main.py", "--resources", "resources.json", "--aot", "-o", out],
               work, reject=why)
        if (out / "main.dist").exists():
            raise RuntimeError("错误路径产生发布物")


def main(mode, cli=None):
    if mode not in ("before", "after", "oracle") or (mode == "oracle") != (cli is None):
        raise ValueError("需要真实 CLI 或单独 CP 模式")
    if sys.flags.optimize or sys.version_info[:3] not in ((3, 9, 25), (3, 12, 13)):
        raise RuntimeError("CPython 对照版本错误")
    if cli is not None and ("RYUPY_RUNTIME_DIR" in os.environ or not cli.is_absolute()):
        raise RuntimeError("禁止外置运行时")
    failed = []
    for case, package, function, layout in (
        ("module-jit", False, False, None), ("package-jit", True, False, None),
        ("function-jit", False, True, None), ("function-dir", False, True, "--aot"),
        ("function-one", False, True, "--onefile")
    ):
        try:
            test(mode, cli, case, package, function, layout)
        except Exception:
            traceback.print_exc()
            failed.append(case)
    if cli:
        for package in (False, True):
            try:
                guard(cli, package)
            except Exception:
                traceback.print_exc()
                failed.append("negative package=" + str(package))
    if failed:
        raise SystemExit(failed)
    print("PASS", mode)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve(strict=True) if len(sys.argv) == 3 else None)
