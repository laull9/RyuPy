"""原生 JIT 单边门：锁定真项目首错和无关正反对照。失败提前不等于业务通过。"""
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CLI = Path(sys.argv[1]).resolve(strict=True)
PY = Path(sys.executable)
STAR = "--experimental-instance-star-source"
BASE = ["--experimental-package-globals", "--instance-module"]
ENV = {k: v for k, v in os.environ.items()
       if not k.startswith(("PYTHON", "RYUPY_"))}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def build(work, label, entry, args, error=None, paths=()):
    out = work / label
    out.mkdir()
    cmd = [CLI, "--native", *args, "build", entry, "-o", out, *paths]
    r = sp.run(cmd, cwd=work, capture_output=True, env=ENV, timeout=90)
    err = r.stderr.decode()
    if error is not None:
        first = err.split("[E0100]", 2)[1] if "[E0100]" in err else err
        require(r.returncode in (1, 2) and all(k in err for k in error)
                and (label != "one-edge" or "tz/_factories.py:8:20" in first)
                and not (out / entry.stem).exists(), (label, r.returncode, err[:600]))
        print(label, "refused:", *error)
        return
    require(r.returncode == 0, (label, err[:600]))
    moved = work / ("搬迁 空格 " + label)
    out.rename(moved)
    require(not any(p.suffix in (".py", ".pyc") for p in moved.rglob("*")), label)
    return moved / entry.stem


def run_product(exe):
    env = dict(ENV, PATH="", PYTHONHOME="/invalid", PYTHONPATH="/invalid")
    return sp.run([exe], capture_output=True, cwd=exe.parent, env=env, timeout=30)


def independent(work):
    src = work / "src"
    pkg = src / "cards"
    pkg.mkdir(parents=True)
    entry = src / "main.py"
    entry.write_text("""import cards
import sys
print(cards.token is cards.sheet.token, cards.os_alias is sys, cards.z is cards.token, cards.same())
print(cards.visible(), hasattr(cards, '_private'))
cards.sheet.later = 12
cards.sheet.token = 456
print(hasattr(cards, 'later'), cards.token is cards.sheet.token)
""")
    (pkg / "__init__.py").write_text("""from .sheet import *
__all__ = ['token']
def same():
    return z is token and os_alias is sheet.os_alias
def visible():
    return [k for k in globals() if not k.startswith('_')]
""")
    leaf = pkg / "sheet.py"
    leaf.write_text("import sys as os_alias\n_private = 5\nif True:\n    token = [5]\nz = token\n")
    cp = sp.run([PY, "-BS", entry], capture_output=True, env=ENV, check=True, timeout=20)
    require(not cp.stderr and cp.stdout.count(b"\n") == 3, "bad CP reference")
    args = [*BASE, "cards", STAR, "cards.sheet"]
    build(work, "package-only", entry, args[:3], ["E0100", "from ... import *"])
    build(work, "wrong", entry, [*args[:-1], "cards.bad"], ["E0100", "cards.bad"])
    build(work, "duplicate", entry, [*args, *args[-2:]], [STAR])
    build(work, "split", entry, args, ["标志不可重复"], [BASE[0], STAR, "cards.other"])
    build(work, "aot", entry, args, ["原生 JIT"], ["--aot"])
    build(work, "no-package", entry, args[-2:], ["E0100", "cards.sheet"])
    exe = build(work, "positive", entry, args)
    pending = []
    for label, code, message in [
        ("overlap", "first=1\nsheet=2", "existing destination key"),
        ("explicit", "x=1\n__all__=['x']", "expected distinct implicit namespaces"),
        ("hook", "def __getattr__(name): return 7", "non-ordinary module"),
    ]:
        leaf.write_text(code + "\n")
        pending.append((build(work, label, entry, args), message))
    for label, code in [("chain", "from .second import *"), ("cycle", "from . import token")]:
        leaf.write_text(code + "\n")
        build(work, label, entry, args, ["E0100", "cards.sheet"])
    shutil.rmtree(src)
    result = run_product(exe)
    require(result.returncode == 0 and result.stdout == cp.stdout and not result.stderr,
            (result.returncode, result.stdout, result.stderr))
    for binary, message in pending:
        r = run_product(binary)
        require(r.returncode == 1 and not r.stdout
                and "NotImplementedError: instance star: " + message in r.stderr.decode(),
                (message, r.returncode, r.stderr[:300]))
    print("source-removed moved native JIT", hashlib.sha256(cp.stdout).hexdigest())


def project(work):
    """只取锁定归档的 .py 文件，不借用宿主包。整包的当前失败不作晋升。"""
    src = work / "locked"
    src.mkdir()
    count = 0
    for row in (ROOT / "tests/projects/lock.tsv").read_text().splitlines():
        if row.partition("\t")[0] not in ("python-dateutil", "six"):
            continue
        name, version, archive, digest, url = row.split("\t")
        require(url.startswith("https://files.pythonhosted.org/"), "unexpected source")
        raw = sp.check_output(["curl", "--proto", "=https", "-fsSL", "--retry", "3", url],
                              timeout=100)
        require(hashlib.sha256(raw).hexdigest() == digest, archive)
        prefix = f"{name}-{version}/" + ("src/" if name == "python-dateutil" else "")
        with tarfile.open(fileobj=io.BytesIO(raw)) as files:
            for item in files:
                if not item.isfile() or not item.name.startswith(prefix):
                    continue
                rel = item.name[len(prefix):]
                if not (rel == "six.py" or rel.startswith("dateutil/") and rel.endswith(".py")):
                    continue
                dst = src / rel
                require(dst.resolve().is_relative_to(src) and not dst.exists(), rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(files.extractfile(item).read())
                count += 1
    require(count == 19, count)
    entry = src / "dateutil_sample.py"
    shutil.copyfile(ROOT / "tests/projects/entries/dateutil_sample.py", entry)
    reference = sp.run([PY, "-BS", entry], capture_output=True, env=ENV, check=True, timeout=20)
    require(not reference.stderr and reference.stdout == b"2020-01-31T10:20:30\n2020-02-29\n2\n", "oracle")
    pkg = [*BASE, "dateutil", "--instance-module", "dateutil.tz"]
    build(work, "default", entry, [], ["E0100", "dateutil/__init__.py:24:24", "globals"])
    build(work, "globals", entry, pkg, ["E0100", "tz/__init__.py:2:17", "from ... import *"])
    build(work, "one-edge", entry, [*pkg, STAR, "dateutil.tz.tz"],
          ["E0100", "tz/_factories.py:8:20", "未知基类 `type`"])


if __name__ == "__main__":
    require(sys.version_info[:3] in ((3, 9, 25), (3, 12, 13)), "pinned CPython only")
    with tempfile.TemporaryDirectory(prefix="single-star-") as tmp:
        independent(Path(tmp))
        project(Path(tmp))
