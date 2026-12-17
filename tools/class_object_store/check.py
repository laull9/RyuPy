import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


CASES = {"scope":"base = 7\nitems = [99]\ni = \"global\"\ndef key(x):\n    print(\"key\", x)\n    return x\ndef value(x, n):\n    print(\"value\", x, n)\n    return n + x\ndef mark(x):\n    print(\"annotation\", x[3])\n    return \"ok\"\nclass Table:\n    base = 100\n    items = [1,2,3]\n    i = \"local\"\n    data: mark(data) = {key(i): value(i, base) for i in items if i != 2}\n    mirror = {x: x + 2 for x in items}\nprint(Table.data, Table.mirror, Table.i, i)\nprint(Table.__annotations__[\"data\"])\n","errors":"def key(i):\n    print(\"key\", i)\n    if i == 2:\n        raise ValueError(\"key-error\")\n    return i\ndef val(i):\n    print(\"val\", i)\n    return i\ndef annotation():\n    print(\"annotation\")\n    raise RuntimeError(\"annotation-error\")\nbefore = \"previous\"\ntry:\n    class before:\n        table: annotation() = {key(i): val(i) for i in [1, 2, 3]}\nexcept ValueError as e:\n    print(str(e), before)\nother = \"kept\"\ntry:\n    class other:\n        table: annotation() = {key(i): val(i) for i in [3]}\nexcept RuntimeError as e:\n    print(str(e), other)\n","postponed":"from __future__ import annotations\ndef unexpected():\n    print(\"bad\")\n    return 5\nclass Table:\n    letters = \"caba\"\n    entries: Missing [ str , int ] = {letter: j for (j, letter) in enumerate(letters)}\nprint(Table.entries, Table.__annotations__[\"entries\"])\nprint(\"j\" in Table.__dict__, \"letter\" in Table.__dict__)\n","nested_control":"class Directory:\n    class Entry:\n        def __init__(self, number):\n            self.number = number\n    Entry.first = Entry(12)\n    Entry.second = Entry(34)\n    saved = Entry.first\nprint(Directory.saved.number, Directory.Entry.second.number)\n"}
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


def check(label, cli, expected, runtime_sha, SOURCE, GOOD):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp)
        src = root / "original"
        src.mkdir()
        entry = src / "entry.py"
        entry.write_text(SOURCE, encoding="utf8")
        print(label, "source", digest(entry), "cli", digest(cli), flush=True)
        output([sys.executable, "-IBS", entry], src, env, GOOD, "CPython")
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



def probe(arm, cli, runtime_sha):
    for name, source in CASES.items():
        with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
            entry = Path(temp) / "entry.py"
            entry.write_text(source, encoding="utf8")
            cp = subprocess.run([sys.executable, "-IBS", entry], cwd=temp, capture_output=True, check=True)
            assert not cp.stderr
            print(name, digest(entry), "CP", cp.stdout, flush=True)
            p = subprocess.run([cli, "--native", "run", entry], cwd=temp, capture_output=True, timeout=90)
            print(arm, name, p.returncode, p.stdout, p.stderr[:1600].decode(errors="replace"), flush=True)
            if arm == "old" and name != "nested_control":
                assert p.returncode == 1 and b"E0100" in p.stderr and not p.stdout
            else:
                assert (p.returncode,p.stdout,p.stderr) == (0,cp.stdout,b"")
            if arm == "new" and name != "nested_control":
                check(arm + "-" + name, cli, cp.stdout, runtime_sha, source, cp.stdout)


if __name__ == "__main__":
    assert sys.version_info[:3] == (3, 12, 13)
    probe(sys.argv[1], Path(sys.argv[2]).resolve(strict=True), sys.argv[3])
