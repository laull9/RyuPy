"""Close pinned ordinary Python consumers over native standalone OneFile."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


REV = "a1f52d6713dd2c2713a881d4f4d86ed68ff71cab"
BLOBS = {
    "sortedlist.py": "e3b58eb92d4f3429c4ccad7f906171652f68a410",
    "__init__.py": "a141dd1de149ff114b2627b91696ccdf6533a8b7",
    "sortedset.py": "be2b8999c5997beaa37cb2ebc04645d24f75bd82",
    "sorteddict.py": "910f2608821ca499c8c5d8f3568b0a58de67d21d"
}



def pinned(path, sha):
    import urllib.request
    import time
    url = f"https://raw.githubusercontent.com/grantjenks/python-sortedcontainers/{REV}/{path}"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=45) as response:
                body = response.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)
    if hashlib.sha1(f"blob {len(body)}\0".encode() + body).hexdigest() != sha:
        raise AssertionError(path)
    print("pinned", path, sha, hashlib.sha256(body).hexdigest(), flush=True)
    return body


def transcript(lines, start, end):
    # Preserve the upstream sequence and arguments. Only replace REPL displayhook
    # on observed expressions with print(repr(...)) for script execution.
    source, expected = [], []
    for index in range(start - 1, end):
        line = lines[index]
        if not line.startswith("    >>> "):
            continue
        instruction = line[8:]
        following = lines[index + 1]
        if following.startswith("    ") and not following.startswith("    >>> "):
            expected.append(following[4:])
            instruction = "print(repr(" + instruction + "))"
        source.append(instruction)
    if not source or not expected:
        raise AssertionError("empty transcript")
    return "\n".join(source) + "\n", ("\n".join(expected) + "\n").encode()


EVENTS = """from sortedcontainers import SortedList, SortedDict, SortedSet
times = SortedList()
pending = SortedDict()
active = SortedSet()
for i in range(4096):
    t = (i * 131) % 4096
    pending[t] = i
    times.add(t)
    active.add(i)
for t in range(1000, 1010):
    active.remove(pending[t])
    del pending[t]
    times.remove(t)
print(len(times), len(pending), len(active))
print(times[1990], times[1991], times[2990])
print(active[0], active[-1])
total = 0
for t in times:
    item = pending[t]
    if item in active:
        total += item
print(total)
"""


def events_oracle():
    left = {i * 131 % 4096: i for i in range(4096)}
    for t in range(1000, 1010):
        del left[t]
    v = sorted(left.values())
    return ("4086 4086 4086\n2000 2001 3000\n%d %d\n%d\n" % (v[0], v[-1], sum(v))).encode()


def audit(binary, root, cwd, clean, expected, label):
    trace = root / "ld"
    trace.mkdir()
    logging = dict(clean, LD_DEBUG="files", LD_DEBUG_OUTPUT=str(trace / "open"))
    output([binary], cwd, logging, expected, label + "-audit")
    logs = sorted(trace.glob("open.*"))
    data = b"".join(p.read_bytes() for p in logs)
    if not data or b"transferring control:" not in data:
        raise AssertionError("missing host loader receipts")
    for token in (b"libpython", b"ryupy.cpython", b"libcoreclr", b"libhostfxr"):
        if token in data.lower():
            raise AssertionError(("unexpected dynamically loaded runtime", token))
    print(label, "loader", len(logs), hashlib.sha256(data).hexdigest(), flush=True)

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



def verify_payload(dist, outer, replay, env):
    """Recreate the Linux RYUPYOF1 archive and check its exact Brotli bytes in the launcher."""
    if dist.is_symlink() or not dist.is_dir() or outer.is_symlink() or not outer.is_file():
        raise AssertionError("not a plain publication")
    nodes = sorted(dist.rglob("*"), key=lambda p: p.relative_to(dist).as_posix().encode())
    if not 1 <= len(nodes) <= 100 or not (dist / "entry").is_file():
        raise AssertionError("unexpected inner tree")
    replay.mkdir()
    raw = replay / "payload.raw"
    with raw.open("xb") as stream:
        stream.write(b"RYUPYOF1")
        stream.write(struct.pack("<I", 5) + b"entry")
        stream.write(struct.pack("<I", len(nodes)))
        for path in nodes:
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise AssertionError(path)
            if path.suffix.lower() in {".py", ".pyc", ".pyo"} or "libpython" in path.name.lower():
                raise AssertionError(path)
            name = path.relative_to(dist).as_posix().encode()
            stream.write(struct.pack("<I", len(name)) + name)
            data = path.read_bytes() if path.is_file() else b""
            stream.write(struct.pack("<BIQ", int(path.is_file()), path.stat().st_mode & 0o777, len(data)))
            stream.write(data)
        stream.write(b"ENDOF001")
    pack = Path(__file__).resolve().parents[2] / "runtime" / "RyuPy.OneFile"
    for name in ("Pack.cs", "Pack.csproj"):
        shutil.copyfile(pack / name, replay / name)
    subprocess.run(["dotnet", "run", "--project", "Pack.csproj", "-c", "Release",
                    "-p:BaseIntermediateOutputPath=obj-pack/", "-p:ImportDirectoryBuildProps=false",
                    "-p:ImportDirectoryBuildTargets=false"], cwd=replay, env=env, check=True, timeout=180)
    br = replay / "payload.br"
    payload = br.read_bytes()
    if not payload or outer.read_bytes().count(payload) != 1:
        raise AssertionError("the reconstructed compressed payload was not unique in the OneFile ELF")
    return {"archive_sha256": digest(raw), "brotli_sha256": digest(br),
            "launcher_sha256": digest(outer), "nodes": len(nodes)}


def check(label, cli, expected, runtime_sha, files, source, cp39):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp)
        src = root / "original"
        src.mkdir()
        entry = src / "entry.py"
        entry.write_text(source, encoding="utf8")
        if files is not None:
            pkg = src / "sortedcontainers"
            pkg.mkdir()
            for name, body in files.items():
                (pkg / name).write_bytes(body)
        print(label, "source", digest(entry), "cli", digest(cli), flush=True)
        for interpret in (sys.executable, cp39):
            output([interpret, "-BS", entry], src, env, expected, label + "-" + interpret)
        output([cli, "--native", "run", entry], src, env, expected, label + "-JIT")
        dest = src / "out"
        subprocess.run([cli, "--native", "build", entry, "--onefile", "-o", dest],
                       cwd=src, env=env, check=True, timeout=900)
        if entry.read_bytes() != source.encode():
            raise AssertionError("source changed")
        if files is not None and any((pkg / p).read_bytes() != b for p, b in files.items()):
            raise AssertionError("package source changed")
        receipt = provenance(dest, dest / "entry.dist" / "entry", runtime_sha)
        dist = dest / "entry.dist"
        manifest = json.loads((dist / "ryupy-artifact.json").read_bytes())
        if (manifest["kind"], manifest["target"]["rid"]) != ("ryupy-native-aot-artifact", "linux-x64"):
            raise AssertionError("wrong inner publication")
        bundle = dest / "entry.onefile"
        if bundle.is_symlink() or list(bundle.iterdir()) != [bundle / "entry"]:
            raise AssertionError("not a standalone OneFile directory")
        receipt.update(verify_payload(dist, bundle / "entry", src / "replay", env))
        print(label, "OneFile provenance", json.dumps(receipt, sort_keys=True), flush=True)
        moved = root / "新 位置"
        moved.mkdir()
        binary = (bundle / "entry").rename(moved / "entry")
        shutil.rmtree(src)
        if src.exists() or list(moved.iterdir()) != [binary] or digest(binary) != receipt["launcher_sha256"]:
            raise AssertionError("OneFile relocation failed")
        header = binary.read_bytes()[:20]
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
            raise AssertionError("not a Linux x64 ELF")
        print(label, "ELF", digest(binary), flush=True)
        cwd = root / "empty"
        cwd.mkdir()
        scratch = root / "extract"
        scratch.mkdir()
        clean = dict(PATH="", HOME=str(cwd), TMPDIR=str(scratch), PYTHONHOME="/invalid",
                     PYTHONPATH="/invalid", DOTNET_ROOT="/invalid", LC_ALL="C.UTF-8")
        output([binary], cwd, clean, expected, label + "-OneFile")
        audit(binary, root, cwd, clean, expected, label)
        if any(scratch.iterdir()) or list(moved.iterdir()) != [binary]:
            raise AssertionError("unexpected residue after OneFile exit")



BOUND = """lst = [9, 11, 13]
item = lst.__getitem__
lst.append(17)
print(item.__self__ is lst)
print(item.__name__, item.__qualname__)
print(item(-1), lst.__getitem__(0))
print(item(slice(1, 4, 2)))
print(list(map(item, [3, 1, 0])))
print(list.__getitem__(lst, 2))
try:
    item(33)
except IndexError:
    print('index')
try:
    item(key=1)
except TypeError:
    print('keyword')
try:
    item()
except TypeError:
    print('arity')
"""
BOUND_EXPECTED = b"True\n__getitem__ list.__getitem__\n17 9\n[11, 17]\n[17, 11, 9]\n13\nindex\nkeyword\narity\n"


def baseline(cli):
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        work = Path(tmp)
        entry = work / "entry.py"
        entry.write_text("lst = [9, 11, 13]\nitem = lst.__getitem__\nprint(item(0))\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
        env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
        old = subprocess.run([cli, "--native", "run", entry], cwd=work, env=env,
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        print("baseline", digest(cli), old.returncode, old.stdout, old.stderr, flush=True)
        if (old.returncode, old.stdout, old.stderr) != (1, b"", b"AttributeError: 'list' object has no attribute '__getitem__'\n"):
            raise AssertionError("expected exact unpatched AttributeError")


if __name__ == "__main__":
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        raise SystemExit("requires CPython 3.12.13")
    _, cli, cp39, runtime_sha = sys.argv
    cli = Path(cli).resolve(strict=True)
    baseline(cli.with_name("cli-baseline"))
    files = {name: pinned("sortedcontainers/" + name, sha) for name, sha in BLOBS.items()}
    lines = pinned("docs/introduction.rst", "aa3ac8b412f2222ec9748422230d12ad60658fad").decode().splitlines()
    cases = {
        "bound": (BOUND, BOUND_EXPECTED),
        "events": (EVENTS, events_oracle()),
        "intro-list": transcript(lines, 68, 155),
        "intro-dict": transcript(lines, 533, 599),
        "intro-set": transcript(lines, 641, 711),
    }
    failures = []
    for label, (source, expected) in cases.items():
        print(label, "source-lines", len(source.splitlines()), "expected", expected, flush=True)
        try:
            check(label, cli, expected, runtime_sha, files, source, cp39)
        except Exception as exc:
            print(label, "FAIL", repr(exc), flush=True)
            failures.append(exc)
        else:
            print(label, "PASS", flush=True)
    if failures:
        raise ExceptionGroup("public workloads", failures)
