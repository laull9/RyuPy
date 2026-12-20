"""区分静态变量零步长与正常耗尽，复核 Linux 单文件的本地链接证据。"""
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


def check(label, cli, expected, runtime_sha, files, source, cp39, verify_jit=True):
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
        scratch = root / "extract"
        scratch.mkdir()
        clean = dict(PATH="", HOME=str(cwd), TMPDIR=str(scratch), PYTHONHOME="/invalid",
                     PYTHONPATH="/invalid", DOTNET_ROOT="/invalid", LC_ALL="C.UTF-8")
        output([binary], cwd, clean, expected, label + "-OneFile")
        audit(binary, root, cwd, clean, expected, label)
        if any(scratch.iterdir()) or list(moved.iterdir()) != [binary]:
            raise AssertionError("unexpected residue after OneFile exit")


def run(cmd, env):
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                          env=env, timeout=120)


def mir_section(mir, name):
    blocks = re.findall(rb"^fn [^\n]*?\b" + name + rb"\([^\n]*\{[^\n]*\n.*?^}\n",
                        mir, re.MULTILINE | re.DOTALL)
    if len(blocks) != 1:
        print(mir.decode("utf-8", errors="replace"), flush=True)
    assert len(blocks) == 1, name
    return blocks[0]


if __name__ == "__main__":
    old, cli, cp39, old_sha, runtime = sys.argv[1:]
    root = Path(__file__).resolve().parents[2]
    entry = root / "tests/e2e/phase1/m1_range_runtime_zero.py"
    static = root / "tests/e2e/phase1/m1_range_terminal_static.py"
    dynamic = root / "tests/e2e/phase3/m3_range_terminal_dynamic.py"
    uncaught = Path(__file__).with_name("uncaught.py")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")

    msg = b"range() arg 3 must not be zero"
    args = b"arg 1\narg 2\narg 3\n"
    caught = args + b"caught " + msg + b"\n"
    base_red = (args + b"body 3\nreturned 7\n" +
                (args + b"else\nreturned 7\n") * 2 +
                args + b"body 3\nreturned 7\n" +
                args + b"body 0\nreturned 7\n" +
                args + b"else\nreturned 7\n")
    good = (caught * 3 +
            args + b"body 3\nreturned 7\n" +
            args + b"body 0\nreturned 7\n" +
            args + b"else\nreturned 7\n")
    for cp in (sys.executable, cp39):
        output([cp, "-IBS", entry], entry.parent, env, good, "CP-caught " + cp)
        p = run([cp, "-IBS", uncaught], env)
        assert (p.returncode, p.stdout) == (1, b"") and p.stderr.endswith(b"ValueError: " + msg + b"\n"), p
    common = {}
    for arm, compiler in (("old", old), ("candidate", cli)):
        mir_p = run([compiler, "--native", "dump", entry, "--emit", "mir"], env)
        assert mir_p.returncode == 0, (arm, mir_p.stderr)
        probe = mir_section(mir_p.stdout, b"probe")
        assert b": dyn" not in probe.splitlines()[0] and b"IterNext" not in probe
        assert (b"RuntimeFn::RangeStep" in probe and b"Eq(" in probe) == (arm == "candidate"), (arm, probe)
        print(arm, "STATIC_ZERO_COUNTED_MIR", probe.decode("utf-8"), flush=True)
        static_dump = run([compiler, "--native", "dump", static, "--emit", "mir"], env)
        dyn_dump = run([compiler, "--native", "dump", dynamic, "--emit", "mir"], env)
        assert static_dump.returncode == dyn_dump.returncode == 0, (static_dump.stderr, dyn_dump.stderr)
        common[arm] = [mir_section(static_dump.stdout, n) for n in (b"unit_up", b"unit_down")]
        common[arm].append(mir_section(dyn_dump.stdout, b"lane"))
        output([compiler, "--native", "run", entry], entry.parent, env,
               good if arm == "candidate" else base_red, arm + "-caught-JIT")
        p = run([compiler, "--native", "run", uncaught], env)
        if arm == "candidate":
            assert (p.returncode, p.stdout) == (1, b"") and p.stderr.endswith(b"ValueError: " + msg + b"\n"), p
        else:
            assert (p.returncode, p.stdout, p.stderr) == (0, b"unexpected body 3\n", b""), p
        print(arm, "UNCAUGHT_JIT", p.returncode, p.stdout, p.stderr, flush=True)
    assert common["old"] == common["candidate"]
    print("UNCHANGED_STATIC_UNITS_AND_DYNAMIC_MIR", hashlib.sha256(b"".join(common["old"])).hexdigest(), flush=True)
    for control in (static, dynamic):
        a = run([sys.executable, "-IBS", control], env)
        b = run([cp39, "-IBS", control], env)
        assert (a.returncode, a.stdout, a.stderr) == (b.returncode, b.stdout, b.stderr) == (0, a.stdout, b"")
        output([cli, "--native", "run", control], control.parent, env, a.stdout, control.stem + "-JIT")

    src = entry.read_text(encoding="utf8")
    check("static-zero-baseline", Path(old), base_red, old_sha, None, src, cp39, verify_jit=False)
    check("static-zero-candidate", Path(cli), good, runtime, None, src, cp39, verify_jit=False)
    print("STATIC_RUNTIME_ZERO_NATIVE_ONEFILE_ACCEPTED", flush=True)
