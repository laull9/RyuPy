"""Check identical input on CPython, stock and fixed JIT/relocated Linux NativeAOT."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


SOURCE = """items = [1, 2, 3, 4, 5]
it = iter(items)
pairs = zip(it, it)
first = next(pairs)
second = next(pairs)
print(first)
print(second)
print(next(pairs, 'end'))
print(next(it, 'tail'))
shared = iter("abcd")
middle = iter("xyz")
print(list(zip(shared, middle, shared)))
print(next(middle))
print(list(zip(items, items)))
print(next(zip(), 'empty'))
"""
COMMON = b"z\n[(1, 1), (2, 2), (3, 3), (4, 4), (5, 5)]\nempty\n"
BAD = b"(2, 2)\n(4, 4)\nend\ntail\n[('b', 'x', 'b'), ('d', 'y', 'd')]\n" + COMMON
GOOD = b"(1, 2)\n(3, 4)\nend\ntail\n[('a', 'x', 'b'), ('c', 'y', 'd')]\n" + COMMON


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def output(cmd, work, env, expected, label):
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    if (p.returncode, p.stdout, p.stderr) != (0, expected, b""):
        raise AssertionError(label)



def provenance(dest, binary, runtime_sha):
    build = (dest / "entry.build").resolve(strict=True)
    attempt, = build.glob("attempt-*")
    attempt = attempt.resolve(strict=True)
    if attempt.parent != build:
        raise AssertionError("attempt escaped build root")
    project, = attempt.rglob("Host.csproj")
    host = project.parent
    xml = ET.parse(project)
    name = xml.findtext("./PropertyGroup/AssemblyName") or ""
    if not name.startswith("RyuPyAotHost_") or xml.findtext("./PropertyGroup/PublishAot") != "true":
        raise AssertionError("unexpected publish host")
    refs = xml.findall("./ItemGroup/Reference/HintPath")
    targets = {Path(n.text).name: Path(n.text).resolve(strict=True) for n in refs}
    if len(refs) != 2 or set(targets) != {"entry.dll", "RyuPy.Runtime.dll"}:
        raise AssertionError(("unexpected host references", targets))
    if any(not p.is_relative_to(attempt) for p in targets.values()):
        raise AssertionError("managed reference escaped build attempt")
    if digest(targets["RyuPy.Runtime.dll"]) != runtime_sha:
        raise AssertionError("staged runtime differs from the matching CLI build")
    rsp, = attempt.rglob("*.ilc.rsp")
    host_dll = name + ".dll"
    inputs = {}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg = line.strip()
        ref = arg.startswith("-r:")
        candidate = Path(arg.removeprefix("-r:").strip('"'))
        key = candidate.name
        if key.lower() == "ryupy.cpython.dll" or "libpython" in key.lower():
            raise AssertionError("unexpected CPython input to ILC")
        if key not in targets and key != host_dll:
            continue
        if key in inputs or ref != (key in targets):
            raise AssertionError(("duplicate or misclassified ILC input", key))
        path = (host / candidate).resolve(strict=True)
        if not path.is_relative_to(attempt):
            raise AssertionError(("ILC input escaped build attempt", path))
        sha = digest(path)
        if key in targets and sha != digest(targets[key]):
            raise AssertionError(("ILC reference is not the staged input", key))
        inputs[key] = {"path": str(path.relative_to(attempt)), "sha256": sha}
    if inputs.keys() != {*targets, host_dll}:
        raise AssertionError(("incomplete actual ILC inputs", inputs))
    sdk = (host / "sdk.version").read_text(encoding="utf-8-sig").strip()
    if sdk != "10.0.403":
        raise AssertionError(("publish SDK changed", sdk))
    elf_sha = digest(binary)
    if digest(host.parent / "publish" / name) != elf_sha:
        raise AssertionError("published ELF differs from distribution")
    return {
        "attempt": attempt.name, "sdk": sdk, "project_sha256": digest(project),
        "response_sha256": digest(rsp), "embedded_runtime_sha256": runtime_sha,
        "elf_sha256": elf_sha, "inputs": inputs
    }


PACKAGE = """from sortedcontainers import SortedList
s = SortedList(range(4000))
print(len(s), s[1990], s[1991], s[2990])
s = SortedList(range(4000))
for i in range(1000, 1010):
    s.remove(i)
print(len(s), s[1990], s[1991], s[2990])
"""
PKG_GOOD = b"4000 1990 1991 2990\n3990 2000 2001 3000\n"
PKG_BAD = b"4000 1990 1991 2990\n3990 2010 2011 3010\n"
REV = "a1f52d6713dd2c2713a881d4f4d86ed68ff71cab"
BLOBS = {
    "sortedlist.py": "e3b58eb92d4f3429c4ccad7f906171652f68a410",
    "__init__.py": "a141dd1de149ff114b2627b91696ccdf6533a8b7",
    "sortedset.py": "be2b8999c5997beaa37cb2ebc04645d24f75bd82",
    "sorteddict.py": "910f2608821ca499c8c5d8f3568b0a58de67d21d"
}


def fetch_package():
    import urllib.request
    files = {}
    for name, sha in BLOBS.items():
        url = f"https://raw.githubusercontent.com/grantjenks/python-sortedcontainers/{REV}/sortedcontainers/{name}"
        with urllib.request.urlopen(url, timeout=45) as r:
            body = r.read()
        if hashlib.sha1(f"blob {len(body)}\0".encode() + body).hexdigest() != sha:
            raise AssertionError(name)
        files[name] = body
        print(name, sha, hashlib.sha256(body).hexdigest(), flush=True)
    return files


def check(label, cli, expected, runtime_sha, files=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp)
        src = root / "original"
        src.mkdir()
        entry = src / "entry.py"
        source = SOURCE if files is None else PACKAGE
        entry.write_text(source, encoding="utf8")
        if files is not None:
            pkg = src / "sortedcontainers"
            pkg.mkdir()
            for name, body in files.items():
                (pkg / name).write_bytes(body)
        print(label, "source", digest(entry), "cli", digest(cli), flush=True)
        output([sys.executable, "-BS", entry], src, env,
               GOOD if files is None else PKG_GOOD, label + "-CPython")
        output([cli, "--native", "run", entry], src, env, expected, label + "-JIT")
        dest = src / "out"
        subprocess.run([cli, "--native", "build", entry, "--aot", "-o", dest],
                       cwd=src, env=env, check=True, timeout=900)
        if entry.read_bytes() != source.encode():
            raise AssertionError("source changed")
        if files is not None and any((pkg / p).read_bytes() != b for p, b in files.items()):
            raise AssertionError("package source changed")
        receipt = provenance(dest, dest / "entry.dist" / "entry", runtime_sha)
        print(label, "NativeAOT provenance", json.dumps(receipt, sort_keys=True), flush=True)
        dist = (dest / "entry.dist").rename(root / "新 位置")
        shutil.rmtree(src)
        for p in dist.rglob("*"):
            if p.is_symlink() or p.suffix in {".py", ".pyc"} or p.name.startswith("libpython"):
                raise AssertionError(p)
        internal = dist / "internal"
        layout = json.loads((internal / ".ryupy-layout.json").read_bytes())
        manifest = json.loads((internal / "ryupy-artifact.json").read_bytes())
        if (layout["entry_kind"], layout["entry"], manifest["kind"], manifest["target"]["rid"]) != (
                "native_aot", "entry", "ryupy-native-aot-artifact", "linux-x64"):
            raise AssertionError("wrong publication")
        binary = dist / "entry"
        if digest(binary) != receipt["elf_sha256"]:
            raise AssertionError("ELF hash changed during relocation")
        header = binary.read_bytes()[:20]
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
            raise AssertionError("not a Linux x64 ELF")
        print(label, "ELF", digest(binary), flush=True)
        cwd = root / "empty"
        cwd.mkdir()
        clean = dict(PATH="", HOME=str(cwd), PYTHONHOME="/invalid",
                     PYTHONPATH="/invalid", DOTNET_ROOT="/invalid", LC_ALL="C.UTF-8")
        output([binary], cwd, clean, expected, label + "-AOT")


if __name__ == "__main__":
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        raise SystemExit("requires CPython 3.12.13")
    _, a, b, old_sha, new_sha = sys.argv
    old, new = (Path(x).resolve(strict=True) for x in (a, b))
    if old_sha == new_sha or digest(old) == digest(new):
        raise AssertionError("CLI arms are identical")
    check("baseline", old, BAD, old_sha)
    check("candidate", new, GOOD, new_sha)

    print("Isolated acceptance passed; starting separate package regression", flush=True)
    files = fetch_package()
    failures = []
    for arm in [("package-old", old, PKG_BAD, old_sha), ("package-new", new, PKG_GOOD, new_sha)]:
        try:
            check(*arm, files=files)
        except Exception as exc:
            print(arm[0], "not verified", repr(exc), flush=True)
            failures.append(exc)
    if failures:
        raise ExceptionGroup("package regression", failures)
