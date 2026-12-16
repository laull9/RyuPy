import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


CASES = {
    "fallback": "if False:\n    zip = None\nprint(list(zip([1, 2], [3, 4])))\nprint(sum([1, 2]))\nsum = 0\nprint(sum)\nprint(len([1, 2]))\nlen = 0\nprint(len)\ndel len\nprint(len([9]))\nlen = None\nprint(len is None)\nrange = range\ndef replacement(n):\n    print(\"replacement\", n)\n    return [41]\ndef arg():\n    global range\n    range = replacement\n    return 2\nread = range\nprint(list(range(arg())))\nprint(list(read(1)))\nprint(list(range(3)))\n",
    "controls": "try:\n    print(missing_value)\nexcept NameError:\n    print(\"unknown\")\nmissing_value = 0\nprint(missing_value)\ndel missing_value\ntry:\n    del missing_value\nexcept NameError:\n    print(\"delete-missing\")\nlen = 4\nprint(len)\ndel len\ntry:\n    del len\nexcept NameError:\n    print(\"delete-is-not-load\")\nprint(len([1]))\ndef probe():\n    try:\n        print(zip)\n    except UnboundLocalError:\n        print(\"local\")\n    zip = None\nprobe()\n"
}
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
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    for name, source in CASES.items():
        with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
            entry = Path(temp) / "entry.py"
            entry.write_text(source, encoding="utf8")
            def run(cmd):
                return subprocess.run(cmd, cwd=temp, env=env, timeout=90, capture_output=True)
            cp = run([sys.executable, "-IBS", entry])
            assert cp.returncode == 0 and not cp.stderr
            print(name, digest(entry), "CP", cp.stdout, flush=True)
            p = run([cli, "--native", "dump", entry, "--emit", "mir"])
            print(arm, name, "MIR", p.returncode, hashlib.sha256(p.stdout).hexdigest(),
                  [line.strip() for line in p.stdout.decode(errors="replace").splitlines()
                   if any(x in line for x in ("LoadDeletedModuleName", "CheckGlobalBound", "CheckModuleDelete"))],
                  p.stderr, flush=True)
            assert p.returncode == 0
            p = run([cli, "--native", "run", entry])
            print(arm, name, "JIT", p.returncode, p.stdout, p.stderr, flush=True)
            if arm == "old" and name == "fallback":
                assert p.returncode != 0 and b"builtin fallback for unbound module name 'zip'" in p.stderr
            else:
                assert (p.returncode, p.stdout, p.stderr) == (0, cp.stdout, b"")
        if arm == "new":
            check(arm + "-" + name, cli, cp.stdout, runtime_sha, source, cp.stdout)


if __name__ == "__main__":
    assert sys.version_info[:3] == (3, 12, 13)
    probe(sys.argv[1], Path(sys.argv[2]).resolve(strict=True), sys.argv[3])
