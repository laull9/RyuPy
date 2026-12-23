"""纯原生显式四模块合同：区分导入后重绑、传递祖先重绑和旧执行令牌。"""
from pathlib import Path
import importlib.util
import os
import hashlib
import shutil
import subprocess
import sys
import tempfile

BASE, CLI, OLD, CP39, CP312, RUNTIME, OUT = (Path(v).resolve(strict=True) for v in sys.argv[1:])
spec = importlib.util.spec_from_file_location("gate", BASE / "tests/validation/native/frozen_disjoint/aot.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
gate.STEM = "entry"
ROOT = """class Stem:
    def route(self):
        return 'root'
"""
ARM = """from source_root import Stem as Base
class Row(Base):
    def route(self):
        return 'left/' + super().route()
"""
JOIN = """from source_a import Row as First
from source_b import Col as Second
from source_root import Stem as Root
import source_root
import source_a
import decoy
# 保存实际导入值，然后公开名称可能重绑为完全独立的同名类。
old_left = First
old_root = Root
{mutation}
print("captured", First is old_left, Root is old_root, source_a.Row is old_left, source_root.Stem is old_root)
class Join(First, Second):
    pass
print("mro", Join.__bases__ == (old_left, Second), Join.__mro__ == (Join, old_left, Second, old_root, object))
print("dispatch", Join().route())
"""
DECOY = "class Stem: pass\nclass Row: pass\n"
ENTRY = "import source_join\n"
STALE = """import state
try:
    import source_root
except ValueError as e:
    print("initial", str(e))
import source_root
print("fresh", source_root.Stem is not state.previous)
source_root.Stem = state.previous
import source_join
"""
CASES = {"clean": "", "left_after": "source_a.Row = decoy.Row", "root_after": "source_root.Stem = decoy.Stem",
         "stale": "", "before": ""}
REFUSAL = b"linked diamond requires exact committed classes"
def graph(case):
    files = {"entry": ENTRY, "source_root": ROOT, "decoy": DECOY, "source_a": ARM,
             "source_b": ARM.replace("class Row", "class Col").replace("'left/'", "'right/'"),
             "source_join": JOIN.format(mutation=CASES[case])}
    if case == "before":
        files["entry"] = "import source_a, decoy\nsource_a.Row = decoy.Row\nimport source_join\n"
    if case == "stale":
        files.update(entry=STALE, state="fail = True\nprevious = None\n")
        files["source_root"] = "import state\n" + ROOT + """if state.fail:
    state.fail = False
    state.previous = Stem
    raise ValueError("retry")
"""
    return files
def observe(cmd, cwd, where, env=None, timeout=240):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    for ext, data in (("out", p.stdout), ("err", p.stderr), ("exit", str(p.returncode).encode())):
        (where.parent / (where.name + "." + ext)).write_bytes(data)
    return p
def classify(case, p, cp):
    if (p.returncode, p.stdout, p.stderr) == (cp.returncode, cp.stdout, cp.stderr):
        return "exact-cp"
    if p.returncode == 1 and REFUSAL in p.stderr and cp.stdout.startswith(p.stdout) and p.stdout:
        return "ownership-reject-after-prefix"
    return "other"
def run():
    assert not os.environ.get("RYUPY_RUNTIME_DIR")
    for case in CASES:
        folder = OUT / case
        folder.mkdir()
        files = graph(case)
        with tempfile.TemporaryDirectory(prefix="c3-ownership-") as td:
            root = Path(td)
            with tempfile.TemporaryDirectory(dir=root) as stage:
                work = Path(stage)
                for stem, content in files.items():
                    (work / (stem + ".py")).write_text(content)
                entry = work / "entry.py"
                refs = [observe([cp, "-IBS", "-c", "import sys,runpy;sys.path.insert(0,'.');runpy.run_path('entry.py',run_name='__main__')"],
                                work, folder / label) for cp,label in [(CP39,"cp39"),(CP312,"cp312")]]
                a,b = refs
                assert a.returncode == b.returncode == 0 and a.stdout == b.stdout and a.stderr == b.stderr == b"", (case, a, b)
                route = b"right/root" if case == "before" else b"left/right/root"
                assert a.stdout.endswith(b"mro True True\ndispatch " + route + b"\n")
                prefix = {"clean": b"captured True True True True\n", "left_after": b"captured True True False True\n",
                          "root_after": b"captured True True True False\n",
                          "stale": b"initial retry\nfresh True\ncaptured True True True True\n", "before": b"captured True True True True\n"}[case]
                assert a.stdout.startswith(prefix), (case, a.stdout)
                jit = observe([CLI, "--native", "run", entry], work, folder / "jit")
                label = classify(case, jit, a)
                print(case, "JIT", label, jit.returncode, repr(jit.stdout), repr(jit.stderr[-350:]), flush=True)
                want = "ownership-reject-after-prefix" if case in ("before", "stale") else "exact-cp"
                expected_old_jit = observe([OLD,"--native","run",entry],work,folder/"old-jit")
                assert (jit.returncode,jit.stdout,jit.stderr)==(expected_old_jit.returncode,expected_old_jit.stdout,expected_old_jit.stderr),(case,jit,expected_old_jit)
                if case=="clean":
                    prev = work/"old-onefile"
                    blocked=observe([OLD,"--native","build",entry,"--onefile","-o",prev],work,folder/"old-build")
                    assert blocked.returncode==1 and b"E0100" in blocked.stderr and "多继承C3".encode() in blocked.stderr and not list(prev.rglob("*.dll")) and not list(prev.rglob("*.rsp"))
                out = work / "release"
                p = observe([CLI, "--native", "build", entry, "--onefile", "-o", out], work, folder / "build", timeout=1800)
                if p.returncode:
                    print(case, "BUILD", p.returncode, repr(p.stderr[-900:]), flush=True)
                    raise RuntimeError("OneFile 未生成")
                exe = gate.inspect(out, "onefile", p.stderr, RUNTIME, (set(files) - {"entry"}) | {"__main__"}, folder)
                dest = root / "移走 标的"
                exe.parent.rename(dest)
            assert not work.exists()
            empty = root / "空"
            empty.mkdir()
            env = dict(HOME=str(empty), TMPDIR=str(empty), PATH="", LC_ALL="C.UTF-8", PYTHONHOME="/absent", PYTHONPATH="/absent", DOTNET_ROOT="/absent")
            native = observe([dest / "entry"], empty, folder / "onefile", env)
            nlabel = classify(case, native, a)
            print(case, "OneFile", nlabel, native.returncode, repr(native.stdout), repr(native.stderr[-350:]), flush=True)
            assert nlabel == want, (case, nlabel, want)
            # 本轮只量边界，不以两实现恰好匹配同一错误冒充 CPython 通过。
            trace_dir = root / "跟踪"
            trace_dir.mkdir()
            again = observe([dest / "entry"], empty, folder / "loader-run", dict(env, LD_DEBUG="libs,files",
                              LD_DEBUG_OUTPUT=str(trace_dir / "loader")))
            trace = b"".join(f.read_bytes() for f in trace_dir.glob("loader.*"))
            assert (again.returncode,again.stdout,again.stderr) == (native.returncode,native.stdout,native.stderr)
            assert trace.count(b"transferring control: ") == 2 and not any(x in trace.lower() for x in gate.DENY)
            (folder / "loader.log").write_bytes(trace)
            (folder / "outcome").write_text(f"jit={label}\nonefile={nlabel}\n")
if __name__ == "__main__":
    run()
