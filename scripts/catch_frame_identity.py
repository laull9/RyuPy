"""仅验证原生 JIT 的可观察 traceback 激活；不授予栈遍历资格，不改动产品。"""
from hashlib import sha256
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
managed = runpy.run_path(str(ROOT / "tests/benchlib/artifact.py"))["verified_managed"]
CLI = ROOT / "target/debug/ryupy"

# 完整例保持原样；下面各例独立编译运行，不以完整例的第一个失败判断其余能力。
ANCHOR = """def leaf(saved, bad):
    try:
        raise ValueError("anchor")
    except ValueError as anchor:
        saved.append(anchor.__traceback__.tb_frame)
    if bad:
        raise ValueError("inner")
    return 47

def caught(saved):
    try:
        raise ValueError("anchor")
    except ValueError as anchor:
        saved.append(anchor.__traceback__.tb_frame)
    assert leaf(saved, False) == 47
    try:
        leaf(saved, True)
    except ValueError as e:
        top = e.__traceback__
        assert top.tb_frame is saved[0]
        assert top.tb_next.tb_frame is saved[2]
        assert top.tb_next.tb_next is None
        top.tb_next = None
    assert leaf(saved, False) == 47
    assert saved[1] is not saved[2] and saved[2] is not saved[3] and saved[1] is not saved[3]
    assert saved[1].f_code is saved[2].f_code is saved[3].f_code
    try:
        raise ValueError("after")
    except ValueError as after:
        assert after.__traceback__.tb_frame is saved[0]

first = []
second = []
caught(first)
caught(second)
assert first[0] is not second[0]
assert first[2] is not second[2]
assert first[2].f_code is second[2].f_code
print(47)
"""
SAME = """def twice(saved):
    try:
        raise ValueError("one")
    except ValueError as first:
        saved.append(first.__traceback__.tb_frame)
    try:
        raise ValueError("two")
    except ValueError as second:
        print(saved[-1] is second.__traceback__.tb_frame)

items = []
twice(items)
twice(items)
print(items[0] is not items[1])
"""
TAIL = """def fail():
    raise ValueError("leaf")

try:
    fail()
except ValueError as e:
    head = e.__traceback__
    tail = head.tb_next
    print(tail.tb_next is None)
"""
CLIP = TAIL + """    head.tb_next = None
    print(head.tb_next is None, e.__traceback__.tb_next is None, tail.tb_next is None)
"""
# 不写 tb_next，不依赖 f_code 或链式比较；每项实际比较结果在输出里独立可见。
CROSS = """def child(log):
    try:
        raise ValueError("anchor")
    except ValueError as a:
        log.append(a.__traceback__.tb_frame)
    raise ValueError("inner")

def parent(log):
    try:
        raise ValueError("anchor")
    except ValueError as a:
        log.append(a.__traceback__.tb_frame)
    try:
        child(log)
    except ValueError as e:
        head = e.__traceback__
        print(head.tb_frame is log[-2], head.tb_next.tb_frame is log[-1])

frames = []
parent(frames)
parent(frames)
print(frames[0] is not frames[2], frames[1] is not frames[3])
"""
CASES = dict(anchor=ANCHOR, same=SAME, tail=TAIL, clip=CLIP, cross=CROSS)


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(label, cmd, cwd, proof, env=None):
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=120)
    (proof / (label + ".stdout")).write_bytes(result.stdout)
    (proof / (label + ".stderr")).write_bytes(result.stderr)
    require(result.returncode == 0, (label, result.returncode, result.stderr[:1000]))
    return result.stdout, result.stderr


def trial(tag, source, pythons, proof, work):
    proof.mkdir()
    out = work / "out"
    with tempfile.TemporaryDirectory(dir=work) as inputs:
        entry = Path(inputs) / (tag + ".py")
        entry.write_text(source)
        print(tag, "source", digest(entry), flush=True)
        a, b = [run(version, [cp, "-IBS", entry], inputs, proof) for version, cp in pythons]
        require(a == b and a[0] and not a[1], ("CP", a, b))
        run("build", [CLI, "--native", "build", entry, "-o", out], inputs, proof)
        require(entry.read_text() == source, "源码漂移")
    # 删除临时输入目录，产物不剥离文件。搬迁后由真实入口启动，不从 PATH 寻找 Python。
    moved = out.rename(work / ("迁移 " + tag))
    dll = managed(moved, tag)
    runtime = dll.parent / "RyuPy.Runtime.dll"
    require(dll.parent == moved / "internal" and digest(runtime) == digest(
        Path(os.environ["RYUPY_RUNTIME_DIR"]) / runtime.name), "运行库漂移")
    stamp = [digest(p) for p in (moved / tag, dll, runtime)]
    print(tag, "apphost PE Runtime", *stamp, flush=True)
    actual = run("jit", [moved / tag], work, proof, {
        "HOME": str(work), "TMPDIR": str(work), "LC_ALL": "C.UTF-8",
        "PATH": "", "PYTHONHOME": "/missing", "PYTHONPATH": "/absent",
        "DOTNET_ROOT": os.environ["DOTNET_ROOT"],
    })
    require(actual == a, ("JIT", actual, "CP", a))
    require(stamp == [digest(p) for p in (moved / tag, dll, runtime)], "运行后入口或 DLL 漂移")
    print(tag, "一致", repr(a[0]), flush=True)


if __name__ == "__main__":
    evidence = Path(os.environ["E"]) / "frames"
    evidence.mkdir()
    pythons = [("3.9.25", Path(sys.argv[1])), ("3.12.13", Path(sys.executable))]
    for version, cp in pythons:
        check = 'import sys; print(sys.implementation.name, sys.version.split()[0], sys.flags.optimize)'
        actual = subprocess.check_output([cp, "-IBS", "-c", check], text=True, timeout=30)
        require(actual.strip() == "cpython " + version + " 0", actual)
        print(version, digest(cp))
    print("script CLI", digest(Path(__file__)), digest(CLI), flush=True)
    failed = []
    for tag, source in CASES.items():
        try:
            with tempfile.TemporaryDirectory() as temp:
                trial(tag, source, pythons, evidence / tag, Path(temp))
        except (OSError, ValueError, RuntimeError, AssertionError, subprocess.SubprocessError) as error:
            failed.append(tag)
            print(tag, "失败", repr(error), flush=True)
    require(not failed, ("失败样例", failed))
