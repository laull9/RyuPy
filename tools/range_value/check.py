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


SOURCE = """def observe(value):
    it = iter(value)
    print(bool(value))
    try:
        print(len(value))
    except TypeError:
        print("type")
    except OverflowError:
        print("overflow")
    print(next(it, "stop"), next(it, "stop"), next(it, "stop"), next(it, "stop"), next(it, "stop"))

hi = 9223372036854775807
lo = -hi - 1
observe(range(0, 0, 1))
observe(range(7, 1, 1))
observe(range(1, 7, 2))
observe(range(7, 1, -2))
observe(range(0, hi, 2))
observe(range(9223372036854775806, hi, 2))
observe(range(-9223372036854775807, lo, -2))
observe(range(hi, lo, lo))
observe(range(lo, hi, hi))
observe(range(lo, hi, 1))
observe(range(hi, lo, -2))
observe(range(lo, hi, 2))
observe(range(hi, lo, -1))
"""
BAD = b"""True
type
stop stop stop stop stop
True
type
stop stop stop stop stop
True
type
1 3 5 stop stop
True
type
7 5 3 stop stop
True
type
0 2 4 6 8
True
type
9223372036854775806 -9223372036854775808 -9223372036854775806 -9223372036854775804 -9223372036854775802
True
type
-9223372036854775807 9223372036854775807 9223372036854775805 9223372036854775803 9223372036854775801
True
type
9223372036854775807 -1 9223372036854775807 -1 9223372036854775807
True
type
-9223372036854775808 -1 9223372036854775806 -3 9223372036854775804
True
type
-9223372036854775808 -9223372036854775807 -9223372036854775806 -9223372036854775805 -9223372036854775804
True
type
9223372036854775807 9223372036854775805 9223372036854775803 9223372036854775801 9223372036854775799
True
type
-9223372036854775808 -9223372036854775806 -9223372036854775804 -9223372036854775802 -9223372036854775800
True
type
9223372036854775807 9223372036854775806 9223372036854775805 9223372036854775804 9223372036854775803
"""
GOOD = b"""False
0
stop stop stop stop stop
False
0
stop stop stop stop stop
True
3
1 3 5 stop stop
True
3
7 5 3 stop stop
True
4611686018427387904
0 2 4 6 8
True
1
9223372036854775806 stop stop stop stop
True
1
-9223372036854775807 stop stop stop stop
True
2
9223372036854775807 -1 stop stop stop
True
3
-9223372036854775808 -1 9223372036854775806 stop stop
True
overflow
-9223372036854775808 -9223372036854775807 -9223372036854775806 -9223372036854775805 -9223372036854775804
True
overflow
9223372036854775807 9223372036854775805 9223372036854775803 9223372036854775801 9223372036854775799
True
overflow
-9223372036854775808 -9223372036854775806 -9223372036854775804 -9223372036854775802 -9223372036854775800
True
overflow
9223372036854775807 9223372036854775806 9223372036854775805 9223372036854775804 9223372036854775803
"""

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


FAILURES = []


def output(cmd, work, env, expected, label):
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    if (p.returncode, p.stdout, p.stderr) != (0, expected, b""):
        FAILURES.append(label)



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


def check(label, cli, expected, runtime_sha):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp)
        src = root / "original"
        src.mkdir()
        entry = src / "entry.py"
        entry.write_text(SOURCE, encoding="utf8")
        print(label, "source", digest(entry), "cli", digest(cli), flush=True)
        output([sys.executable, "-IBS", entry], src, env, GOOD, "CPython3.12.13")
        output([os.environ["CP39"], "-IBS", entry], src, env, GOOD, "CPython3.9.25")
        output([cli, "--native", "run", entry], src, env, expected, label + "-JIT")
        dest = src / "out"
        subprocess.run([cli, "--native", "build", entry, "--aot", "-o", dest],
                       cwd=src, env=env, check=True, timeout=900)
        if entry.read_bytes() != SOURCE.encode():
            raise AssertionError("source changed")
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

    if FAILURES:
        raise AssertionError(FAILURES)
