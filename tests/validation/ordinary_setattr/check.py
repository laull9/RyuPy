"""JIT protocol comparison, NOT a compiled attrs package.

Usage: python -IBS check.py /path/to/ryupy /path/to/attrs-23.2.0.tar.gz
CPython runs both the original attrs decorator and a closure projection. RyuPy
runs only the projection, using the exact setter body from the checked sdist.
"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ARCHIVE = "935dc3b529c262f6cf76e50877d35a4bd3c1de194fd41f47a2b7ae8f19971f30"

HOOK = """events = []
def hook(obj, field, value):
    events.append(value)
    if value < 0:
        raise ValueError("rejected")
    return value + 2
"""
CONSUMER = """p = Profile()
for i in range(4):
    p.age = i
    print(p.age)
setattr(p, "city", "hello")
try:
    setattr(p, "age", -1)
except ValueError as e:
    print(str(e))
print(p.age, p.city, events)
"""


def stage(root, archive):
    if sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError("expected the locked attrs 23.2.0 sdist")
    oracle = root / "oracle"
    with tarfile.open(archive) as src:
        for f in src:
            if f.name.startswith("attrs-23.2.0/src/attr/") and f.isfile() and f.name.endswith(".py"):
                path = oracle / Path(f.name).relative_to("attrs-23.2.0/src")
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(src.extractfile(f).read())
    lines = (oracle / "attr/_make.py").read_bytes().splitlines(keepends=True)
    (oracle / "original.py").write_text("import attr\n" + HOOK + """@attr.s(slots=False)
class Profile:
    age = attr.ib(init=False, on_setattr=hook)
""" + CONSUMER)
    # Original _obj_setattr alias and nested closure body, no import of
    # third-party business code in the native process or provider path.
    return lines[33] + (HOOK + """class Profile:
    pass
def install(sa_attrs):
    if sa_attrs:
""").encode() + b"".join(lines[1173:1182]) + ("""        Profile.__setattr__ = __setattr__
install({"age": ("age", hook)})
""" + CONSUMER).encode()


def oracle(entry):
    command = "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')"
    p = subprocess.run([sys.executable, "-IBS", "-c", command, entry.parent, entry],
                       capture_output=True, timeout=60, check=True)
    if p.stderr or not p.stdout:
        raise RuntimeError((entry, p.stderr))
    return p.stdout


def main(cli, archive):
    import os
    import shutil
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        closure = stage(root, archive)
        original = oracle(root / "oracle/original.py")
        for name in ("setter", "slots", "closure", "recursion", "super_hook", "unsupported"):
            folder = root / name
            folder.mkdir()
            entry = folder / (name + ".py")
            entry.write_bytes(closure if name == "closure" else (HERE / entry.name).read_bytes())
            expected = oracle(entry)
            if name == "closure" and expected != original:
                raise RuntimeError("projection differs from original attrs")
            # A general callable descriptor is out of scope. CP invokes it;
            # here require an explicit refusal before any instance write.
            if name == "unsupported":
                if expected.splitlines() != [b"callback v 3", b"False"]:
                    raise RuntimeError("unexpected CP callback semantics")
                expected = ("unsupported" + os.linesep + "False" + os.linesep).encode()
            dist = root / (name + "-dist")
            subprocess.run([cli, "--native", "build", entry, "-o", dist],
                           cwd=folder, timeout=180, check=True)
            shutil.rmtree(folder)
            moved = dist.rename(root / (name + " 搬迁 产物"))
            for pic in ("0", "1"):
                app = moved / (name + (".exe" if os.name == "nt" else ""))
                p = subprocess.run([app], cwd=moved, capture_output=True, timeout=60,
                                   env=dict(os.environ, PATH="", PYTHONHOME="/absent",
                                             PYTHONPATH="/absent", RYUPY_PIC=pic))
                if p.returncode or p.stderr or p.stdout != expected:
                    raise RuntimeError((name, pic, p.returncode, p.stdout, p.stderr, expected))
                print(name, pic, sha256(expected).hexdigest(), flush=True)


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
