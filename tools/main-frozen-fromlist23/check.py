"""Read-only native direct globals publication boundary diagnostic."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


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
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def output(cmd, work, env, expected, label):
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    if callable(expected):
        if not expected(p):
            raise AssertionError(label)
        return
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


def check(label, cli, expected, runtime_sha, files, source, cp39, verify_jit=True, cwd_files=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp)
        src = root / "original"
        src.mkdir()
        entry = src / "entry.py"
        entry.write_text(source, encoding="utf8")
        if files is not None:
            pkg = src
            for name, body in files.items():
                (pkg / name).parent.mkdir(exist_ok=True, parents=True)
                (pkg / name).write_bytes(body)
        print(label, "source", digest(entry), "cli", digest(cli), flush=True)
        if verify_jit and not callable(expected):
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
        if cwd_files is not None:
            for name, data in cwd_files.items():
                (cwd / name).write_bytes(data)
        scratch = root / "extract"
        scratch.mkdir()
        clean = dict(PATH="", HOME=str(cwd), TMPDIR=str(scratch), PYTHONHOME="/invalid",
                     PYTHONPATH="/invalid", DOTNET_ROOT="/invalid", LC_ALL="C.UTF-8")
        output([binary], cwd, clean, expected, label + "-OneFile")
        audit(binary, root, cwd, clean, expected, label)
        if cwd_files is not None and any((cwd / n).read_bytes() != b for n, b in cwd_files.items()):
            raise AssertionError("runtime modified the reader fixture")
        if any(scratch.iterdir()) or list(moved.iterdir()) != [binary]:
            raise AssertionError("unexpected residue after OneFile exit")


def run(cmd, env, cwd):
    return subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                          env=env, timeout=120)



if __name__ == "__main__":
    import io
    import tarfile
    import urllib.request
    cli, cp39, sha, old = sys.argv[1:]
    repo = Path(__file__).resolve().parents[2]
    here = repo / "tests/fixtures/native_named_fromlist"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    previous_root = repo / "tests/fixtures/native_fromlist_proof"
    previous = run([old, "--native", "run", previous_root / "entry.py"], env, previous_root)
    print("OLD unfounded package absence", previous.returncode, previous.stdout, previous.stderr, flush=True)
    oracle_boundary = b"(81, 'origin', True)\nregular CP absence\n"
    compiled_boundary = b"(81, 'origin', True)\nno compiled absence proof\n"
    assert (previous.returncode, previous.stdout, previous.stderr) == (0, oracle_boundary, b"")
    for interpret in (sys.executable, cp39):
        output([interpret, "-BS", previous_root / "entry.py"], previous_root, env, oracle_boundary, "boundary CP")
    output([cli, "--native", "run", previous_root / "entry.py"], previous_root, env, compiled_boundary, "boundary JIT")
    proof_files = {p.relative_to(previous_root).as_posix():p.read_bytes() for p in previous_root.rglob("*") if p.is_file() and p.suffix in {".py", ".marker"} and p.name != "entry.py"}
    assert "origin/ambiguous.marker" in proof_files
    check("named-negative-proof", Path(cli), compiled_boundary, sha, proof_files, (previous_root/"entry.py").read_text(encoding="utf8"), cp39, verify_jit=False)
    expected = b"""3 4 ['a', 'b', 'a', 'b']
3 4 ['a', 'a', 'a', 'a']
(3, 4) ['a', 'b', 'a', 'b']
61 61 ['cache']
(9, 10) ['nested', 'a', 'b', 'a', 'b', 'nested', 'a', 'b', 'a', 'b']
True 73 4 ['child', 'child-body', 'b', 'b']
True False ['child', 'child']
before previous prepare stopped ['a', 'boom']
child failure previous broken child False ['a', 'broken', 'broken-body']
after 4 p True True ['a', 'absent', 'b', 'a', 'absent']
"""
    files = {p.relative_to(here).as_posix():p.read_bytes() for p in here.rglob("*.py") if p.name != "entry.py"}
    check("native-fromlist", Path(cli), expected, sha, files, (here / "entry.py").read_text(encoding="utf8"), cp39)
    here = repo / "tests/fixtures/native_fromlist_failure"
    expected = b"""cycle cannot import name 'absent' from partially initialized module 'pending' (most likely due to a circular import) (ORIGIN) pending True True
after cycle False
after rollback False False
base cannot import name 'absent' from 'plain' (ORIGIN) plain ORIGIN
file cannot import name 'absent' from 'plain' (changed.py) plain changed.py
spec origin cannot import name 'absent' from 'plain' (changed.py) plain changed.py
mark cannot import name 'absent' from partially initialized module 'plain' (most likely due to a circular import) (changed.py) plain changed.py
no spec cannot import name 'absent' from 'plain' (changed.py) plain changed.py
no file cannot import name 'absent' from 'plain' (unknown location) plain None
"""
    files = {p.relative_to(here).as_posix():p.read_bytes() for p in here.rglob("*.py") if p.name != "entry.py"}
    check("native-fromlist-errors", Path(cli), expected, sha, files, (here / "entry.py").read_text(encoding="utf8"), cp39)
    spec = next(l.split("\t") for l in (repo / "tests/projects/lock.tsv").read_text().splitlines() if l.startswith("python-dateutil\t"))
    assert spec[1] == "2.9.0.post0" and spec[3] == "37dd54208da7e1cd875388217d5e00ebd4179249f90fb72437e91a35459a0ad3"
    with urllib.request.urlopen(spec[4], timeout=45) as res:
        data = res.read(1000000)
    assert len(data) == 342432 and hashlib.sha256(data).hexdigest() == spec[3]
    prefix = "python-dateutil-2.9.0.post0/src/"
    sources = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if not (member.isfile() and member.name.startswith(prefix + "dateutil/") and member.name.endswith(".py")):
                continue
            rel = Path(member.name[len(prefix):])
            assert not rel.is_absolute() and ".." not in rel.parts and rel.as_posix() not in sources
            sources[rel.as_posix()] = archive.extractfile(member).read()
    assert "dateutil/__init__.py" in sources and "dateutil/_version.py" in sources
    public = """import dateutil
print(dateutil.__version__)
names = dir(dateutil)
print([key for key in ('parser', 'relativedelta', 'easter', '__dir__', 'not_a_member') if key in names])
try:
    dateutil.not_a_member
except AttributeError as exc:
    print(str(exc))
"""
    expected = b"2.9.0.post0\n['parser', 'relativedelta', 'easter', '__dir__']\nmodule 'dateutil' has not attribute 'not_a_member'\n"
    check("unmodified-package-dir", Path(cli), expected, sha, sources, public, cp39)
    print("FROZEN_NAMED_FROMLIST_ACCEPTED", flush=True)
