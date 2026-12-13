"""已完成原生子模块 → 加载中的父包 → 单个冷读者。不是通用循环导入。"""
from pathlib import Path
import hashlib
import shutil
import subprocess as sp
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import BASE, CLI, ENV, PY, build, require, run_product
from ordered import PLAN, ORDER

KEY = "__badge__"
PUBLISH = "from .typeset import __badge__\n"
INIT = """head = 0
from .basis import *
from .typeset import *
from .typeset import __badge__
from .panel import *
def order():
    return [k for k in globals() if not k.startswith('_')]
"""
SOURCE = """class Ticket:
    def __eq__(self, other):
        raise ValueError("unexpected equality")
__badge__ = Ticket
head = Ticket()
"""
READER = "from . import __badge__\nrecord = __badge__\n"


def fixture(work):
    pkg = work / "src" / "dispatch"
    pkg.mkdir(parents=True)
    entry = pkg.parent / "demo.py"
    entry.write_text("""import dispatch
print(dispatch.order())
print(dispatch.record is dispatch.typeset.Ticket, dispatch.__badge__ is dispatch.panel.__badge__)
dispatch.typeset.__badge__ = 17
print(dispatch.record is dispatch.__badge__, dispatch.record is dispatch.typeset.__badge__)
""")
    parent, issuer, reader = [pkg / (name + ".py") for name in ("__init__", "typeset", "panel")]
    (pkg / "basis.py").write_text("receipt = 10\n")
    parent.write_text(INIT)
    issuer.write_text(SOURCE)
    reader.write_text(READER)
    expected = (b"['head', 'basis', 'receipt', 'typeset', 'Ticket', 'panel', 'record', 'order']\n"
                b"True True\nTrue False\n")
    cp = sp.run([PY, "-BS", entry], capture_output=True, env=ENV, timeout=20)
    require(cp.returncode == 0 and not cp.stderr and cp.stdout == expected, ("publisher", cp))
    # 普通 CPython 会读取被替换的槽，也会在没有槽时发现同名子模块。首切显式拒绝这两种语义。
    parent.write_text(INIT.replace(PUBLISH, PUBLISH + "__badge__ = 17\n"))
    cp = sp.run([PY, "-BS", entry], capture_output=True, env=ENV, timeout=20)
    require(cp.returncode == 0 and not cp.stderr and cp.stdout.endswith(b"False True\nTrue True\n"), cp)
    parent.write_text(INIT.replace(PUBLISH, ""))
    child = pkg / (KEY + ".py")
    child.write_text("raise RuntimeError('fallback child executed')\n")
    cp = sp.run([PY, "-BS", entry], capture_output=True, env=ENV, timeout=20)
    require(cp.returncode == 1 and cp.stderr.endswith(b"RuntimeError: fallback child executed\n"), cp)
    print("published CP, rebind, child discovery", sys.version.split()[0],
          hashlib.sha256(expected).hexdigest(), flush=True)
    return entry, parent, issuer, reader, child, expected


def publication(work):
    entry, parent, issuer, reader, child, expected = fixture(work)
    base = [*BASE, "dispatch", PLAN, ORDER]
    args = [*base[:-1], ORDER + ":" + KEY]
    reject = ["E0100", "不授权子模块发现"]
    build(work, "fallback-child", entry, args, reject)
    parent.write_text(INIT)
    build(work, "child-collision", entry, args, reject)
    child.unlink()
    build(work, "missing-proof", entry, base, ["E0100", "有序实例星号"])
    build(work, "publish-aot", entry, args, ["原生 JIT"], ["--aot"])
    for i, key in enumerate(["__name__", "__loader__", "__all__", "__package__", "public", "_other"]):
        build(work, "wrong-plan-" + str(i), entry, [*base[:-1], ORDER + ":" + key], reject)
    for label, change in [
        ("no-publish", ""), ("alias", PUBLISH.rstrip() + " as __badge__\n"),
        ("other-source", PUBLISH.replace("typeset", "basis")), ("twice", PUBLISH * 2),
        ("rebind", PUBLISH + "__badge__ = 17\n"),
    ]:
        parent.write_text(INIT.replace(PUBLISH, change))
        build(work, label, entry, args, reject)
    parent.write_text(INIT)
    issuer.write_text(SOURCE.replace("__badge__ = Ticket\n", ""))
    build(work, "not-defined", entry, args, reject)
    issuer.write_text(SOURCE)
    for label, change in [
        ("late", "a = 1\n" + READER), ("missing-read", "record = 1\n"),
        ("alias-read", READER.replace("import __badge__", "import __badge__ as __badge__")),
        ("read-again", "from . import __badge__\n" + READER),
        ("nested", "def read(): from . import __badge__\n"),
        ("star-child", READER + "from .basis import *\n"),
    ]:
        reader.write_text(change)
        build(work, label, entry, args, reject)
    # 同时改动两个命名操作数，不能重签旧授权。
    for path, body in [(parent, INIT), (issuer, SOURCE), (reader, READER)]:
        path.write_text(body.replace(KEY, "_other"))
    build(work, "joint-drift", entry, args, reject)
    parent.write_text(INIT)
    issuer.write_text(SOURCE)
    reader.write_text(READER)
    positive = build(work, "published", entry, args)
    pe = (positive.parent / "internal" / "demo.dll").read_bytes()
    require(all(name in pe for name in (b"BindOrderedStarPlan\0", b"ImportOrderedInstanceStar\0",
                                         b"BindOrderedParentRead\0", b"PublishOrderedName\0",
                                         b"ReadOrderedParent\0")), "missing publication ABI")
    shutil.rmtree(entry.parent)
    r = run_product(positive)
    require(r.returncode == 0 and not r.stderr and r.stdout == expected, ("published", r.stderr, r.stdout))
    print("published private key, moved native JIT", hashlib.sha256(expected).hexdigest())


if __name__ == "__main__":
    require(sys.version_info[:3] in ((3, 9, 25), (3, 12, 13)), "pinned CPython only")
    require(len(sys.argv) == 2 and CLI.is_file(), "one native compiler")
    with tempfile.TemporaryDirectory(prefix="published-star-") as tmp:
        publication(Path(tmp))
