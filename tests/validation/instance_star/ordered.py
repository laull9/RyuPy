"""有序同包星号：只验证独立主动选择的原生 JIT，非父包回读、多层依赖或 AOT。"""
from pathlib import Path
import hashlib
import shutil
import subprocess as sp
import sys
import tempfile

# -I 禁止隐式导入当前目录；只复用同一检出中已审阅的构建、搬迁、退出码协议。
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import BASE, CLI, ENV, PY, STAR, build, require, run_product

PLAN = "--experimental-instance-star-plan"
NAMES = ["dispatch.basis", "dispatch.typeset", "dispatch.panel"]
ORDER = ",".join(NAMES)


def fixture(work):
    pkg = work / "src" / "dispatch"
    pkg.mkdir(parents=True)
    main = pkg.parent / "demo.py"
    main.write_text("""import dispatch
print(dispatch.order())
print(dispatch.receipt, dispatch.last, dispatch.head is dispatch.typeset.head)
print(dispatch.Ticket is dispatch.typeset.Ticket)
dispatch.typeset.head = 17
print(dispatch.head is dispatch.typeset.head)
""")
    parent = pkg / "__init__.py"
    init = """head = 0
from .basis import *
from .typeset import *
from .panel import *
def order():
    return [k for k in globals() if not k.startswith('_')]
"""
    parent.write_text(init)
    basis = pkg / "basis.py"
    basis.write_text("receipt = 10\nhead = 2\n")
    (pkg / "typeset.py").write_text("""class Ticket:
    def __eq__(self, other):
        raise ValueError("unexpected equality")
head = Ticket()
""")
    panel = pkg / "panel.py"
    panel.write_text("last = 21\n")
    cp = sp.run([PY, "-BS", main], cwd=work, capture_output=True, env=ENV, check=True, timeout=20)
    expected = (b"['head', 'basis', 'receipt', 'typeset', 'Ticket', 'panel', 'last', 'order']\n"
                b"10 21 True\nTrue\nFalse\n")
    require(not cp.stderr and cp.stdout == expected, ("ordered CP", cp.stderr, cp.stdout))
    print("flat CP", sys.version.split()[0], hashlib.sha256(expected).hexdigest(), flush=True)
    return main, init, parent, basis, panel, expected


def ordered(work):
    entry, init, parent, basis, panel, expected = fixture(work)
    base = [*BASE, "dispatch"]
    args = [*base, PLAN, ORDER]
    reject = ["E0100", "有序实例星号"]
    build(work, "unselected", entry, base, ["E0100", "from ... import *"])
    build(work, "old-single", entry, [*base, STAR, NAMES[0]], ["E0100", NAMES[0]])
    build(work, "mixed", entry, [*args, STAR, NAMES[0]], ["标志不可重复"])
    build(work, "split-plan-missing", entry, args, [BASE[0], "required arguments"], [PLAN, ORDER], expected_exit=2)
    build(work, "split-plan", entry, args, ["标志不可重复"], [BASE[0], PLAN, ORDER])
    build(work, "repeat-plan", entry, [*args, PLAN, ORDER], [PLAN, "multiple times"], expected_exit=2)
    build(work, "ordered-aot", entry, args, ["原生 JIT"], ["--aot"])
    for label, names in [
        ("reversed", list(reversed(NAMES))), ("short", NAMES[:2]),
        ("single", NAMES[:1]), ("empty-element", [*NAMES, ""]),
        ("repeat-child", [NAMES[0], NAMES[0], NAMES[2]]),
    ]:
        build(work, label, entry, [*base, PLAN, ",".join(names)], reject)
    for label, change in [
        ("repeat-site", init.replace(".typeset", ".basis")),
        ("call-before", init.replace("head = 0", "head = globals()")),
        ("gap", init.replace("from .panel", "gap=1\nfrom .panel")),
        ("conditional", init.replace("from .basis", "if True:\n    from .basis")),
    ]:
        parent.write_text(change)
        build(work, label, entry, args, reject)
    parent.write_text(init)
    for label, change in [
        ("partial-parent", "from . import head\n"),
        ("hidden-import", "def f(): from . import head\n"),
        ("chain", "from .typeset import *\n"),
        ("custom-exports", "__all__=[]\n"),
    ]:
        panel.write_text(change)
        build(work, label, entry, args, reject)
    panel.write_text("last = 21\n")
    positive = build(work, "ordered", entry, args)
    pe = (positive.parent / "internal" / "demo.dll").read_bytes()
    require(all(name in pe for name in (b"BindOrderedStarPlan\0", b"ImportOrderedInstanceStar\0"))
            and not any(name in pe for name in (b"ImportInstanceStar\0", b"ImportInstanceStarWithStableOverlap\0",
                                                b"BindOrderedParentRead\0", b"PublishOrderedName\0",
                                                b"ReadOrderedParent\0")),
            "ordered PE method identities")
    basis.write_text("receipt = 10\nhead = []\n")
    negative = build(work, "ordered-unsafe", entry, args)
    shutil.rmtree(entry.parent)
    r = run_product(positive)
    require(r.returncode == 0 and not r.stderr and r.stdout == expected, ("ordered", r.stderr, r.stdout))
    r = run_product(negative)
    require(r.returncode == 1 and not r.stdout and "instance star: unsafe old binding" in r.stderr.decode(),
            ("unsafe second site", r.returncode, r.stderr))
    print("ordered flat, moved native JIT", hashlib.sha256(expected).hexdigest())


if __name__ == "__main__":
    require(sys.version_info[:3] in ((3, 9, 25), (3, 12, 13)), "pinned CPython only")
    require(len(sys.argv) == 2 and CLI.is_file(), "one native compiler")
    with tempfile.TemporaryDirectory(prefix="ordered-star-") as tmp:
        ordered(Path(tmp))
