"""受控单键命名先行：位置、活别名和显式拒绝，仅原生 JIT。"""
import hashlib
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import BASE, CLI, ENV, PY, build, require, run_product
from ordered import PLAN

NAME = "from .issuer import _badge\n"
STAR = "from .issuer import *\n"
INIT = "from .seed import *\n" + NAME + STAR + "from .reader import *\n"
ISSUER = """shared = []
_badge = shared
def swap():
    global shared
    shared = []
def restore():
    global shared
    del shared
    shared = _badge
"""
READER = "from . import _badge\nseen = _badge\n"
ENTRY = """import pallet.issuer as current
import pallet
import sys
print([n for n in pallet.__dict__ if n == "_badge" or not n.startswith("_")])
d = current.__dict__
old = current.shared
print(current is sys.modules["pallet.issuer"], old is pallet._badge, old is pallet.reader._badge)
old.append(5)
print(pallet.seen, pallet.shared is old)
pallet.swap()
print(pallet.shared is old, d["shared"] is old, current.shared is d["shared"])
print([n for n in d if not n.startswith("_")])
pallet.restore()
print([n for n in d if not n.startswith("_")])
print(current.shared is old, pallet.shared is old)
current._badge = [12]
print(current._badge, pallet._badge, pallet._badge is pallet.reader._badge)
"""
EXPECTED = b"""['seed', 'token', 'issuer', '_badge', 'shared', 'swap', 'restore', 'reader', 'seen']
True True True
[5] True
True False True
['shared', 'swap', 'restore']
['swap', 'restore', 'shared']
True True
[12] [5] True
"""


def phase_controls(work, entry, issuer, reader, args, refusal):
    # 真实循环中，来源看不到尚未发布的私有键和来源挂接，读者只见此前已写的键。
    observe = ("import pallet as _p\n"
               "print([n for n in _p.__dict__ if n == '_badge' or not n.startswith('_')])\n")
    issuer.write_text(observe + ISSUER)
    reader.write_text(observe + READER)
    r = sp.run([PY, "-EBS", entry], env=ENV, capture_output=True, timeout=20)
    require(r.returncode == 0 and not r.stderr and r.stdout == (
        b"['seed', 'token']\n['seed', 'token', 'issuer', '_badge', 'shared', 'swap', 'restore']\n"
        + EXPECTED), (r.stdout, r.stderr))
    build(work, "arbitrary-cycle", entry, args, refusal)
    reader.write_text(READER)
    # 缺键时 CP 会真实触发模块钩子，或导入同名的合格子模块。这两种均不在授权域。
    issuer.write_text("def __getattr__(key):\n"
                      "    if key == '_badge': raise RuntimeError('getter')\n"
                      "    raise AttributeError(key)\n")
    for label in ("getter", "qualified-child"):
        package = issuer.with_suffix("")
        if label == "qualified-child":
            issuer.unlink()
            package.mkdir()
            (package / "__init__.py").write_text("shared = []\n")
            (package / "_badge.py").write_text("raise RuntimeError('qualified-child')\n")
        result = sp.run([PY, "-EBS", entry], env=ENV, capture_output=True, timeout=20)
        require(result.returncode == 1 and not result.stdout and
                result.stderr.endswith(("RuntimeError: " + label + "\n").encode()), result)
        build(work, label, entry, args, refusal)
    shutil.rmtree(package)
    issuer.write_text(ISSUER)


def gate(work):
    src = work / "src"
    pkg = src / "pallet"
    pkg.mkdir(parents=True)
    entry = src / "main.py"
    entry.write_text(ENTRY)
    (pkg / "seed.py").write_text("token = 3\n")
    parent = pkg / "__init__.py"
    issuer = pkg / "issuer.py"
    reader = pkg / "reader.py"
    parent.write_text(INIT)
    issuer.write_text(ISSUER)
    reader.write_text(READER)
    base = [*BASE, "pallet", PLAN, "pallet.seed,pallet.issuer,pallet.reader"]
    args = [*base[:-1], base[-1] + ":_badge"]
    refusal = ["E0100", "不授权子模块发现"]
    cp = sp.run([PY, "-EBS", entry], env=ENV, capture_output=True, timeout=20)
    require(cp.returncode == 0 and not cp.stderr and cp.stdout == EXPECTED, (cp.stdout, cp.stderr))
    print("named-first CP", sys.version.split()[0], hashlib.sha256(cp.stdout).hexdigest(), flush=True)
    build(work, "no-plan", entry, base[:3], ["E0100", "from ... import *"])
    build(work, "plan-no-key", entry, base, ["E0100", "有序实例星号"])
    build(work, "aot", entry, args, ["原生 JIT"], ["--aot"])
    for label, path, code in [
        ("early-write", parent, "attempt = 1\n" + INIT),
        ("wrong-source", parent, INIT.replace(NAME, NAME.replace("issuer", "seed"))),
        ("wrong-alias", parent, INIT.replace(NAME, NAME.rstrip() + " as _badge\n")),
        ("multiple", parent, INIT.replace(NAME, NAME.rstrip() + ", shared\n")),
        ("twice", parent, INIT.replace(NAME, NAME * 2)),
        ("retarget", parent, INIT.replace(STAR, "from .seed import *\n")),
        ("rebind", parent, INIT.replace(STAR, "_badge = 9\n" + STAR)),
        ("omitted", issuer, ISSUER.replace("_badge = shared\n", "")),
        ("early-cycle", issuer, "from . import token\n" + ISSUER),
        ("call", issuer, ISSUER + "swap()\n"),
        ("sibling", reader, READER + STAR),
    ]:
        saved = path.read_text()
        path.write_text(code)
        build(work, label, entry, args, refusal)
        path.write_text(saved)
    phase_controls(work, entry, issuer, reader, args, refusal)
    child = pkg / "_badge.py"
    child.write_text("raise RuntimeError('child')\n")
    # 已发布键优先，CP 不执行父包同名子模块；实验仍保守拒绝。
    present = sp.run([PY, "-EBS", entry], env=ENV, capture_output=True, timeout=20)
    require(present.returncode == 0 and not present.stderr and present.stdout == EXPECTED, present)
    build(work, "child", entry, args, refusal)
    child.unlink()
    exe = build(work, "named-first", entry, args)
    pe = (exe.parent / "internal" / "main.dll").read_bytes()
    require(b"BindOrderedParentRead\0" not in pe and all(name + b"\0" in pe for name in (
        b"BindNamedBeforeStar", b"BindOrderedStarPlan", b"ImportOrderedInstanceStar",
        b"PublishOrderedName", b"ReadOrderedParent")), "wrong named-first ABI")
    shutil.rmtree(src)
    r = run_product(exe)
    require(r.returncode == 0 and not r.stderr and r.stdout == cp.stdout, (r.stdout, r.stderr))
    print("named-first moved native JIT", hashlib.sha256(r.stdout).hexdigest())


if __name__ == "__main__":
    require(sys.version_info[:3] in ((3, 9, 25), (3, 12, 13)), "pinned CPython only")
    require(len(sys.argv) == 2 and CLI.is_file(), "one compiler")
    with tempfile.TemporaryDirectory(prefix="named-first-") as tmp:
        gate(Path(tmp))
