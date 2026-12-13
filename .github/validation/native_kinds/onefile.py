"""同一临时 on CLI 和未改动的源文件；仅检查 Linux x64 的私有 OneFile 输入以及单件运行。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


DENY = (b"libpython", b"cpython", b"libcoreclr", b"libhostfxr", b"libhostpolicy")
STATIC = ("internal static class Program { private static int Main(string[] args) => "
          "global::RyuPy.Generated.Module.Main(args); }\n")


def sha(path):
    assert path.is_file() and not path.is_symlink(), path
    return sha256(path.read_bytes()).hexdigest()


def refs_ok(refs, pe, rt):
    return all([p for p in refs if p.name.casefold() == expected.name.casefold()] == [expected]
               for expected in (pe, rt))


def payload(dist, pe, rt, sdk):
    # 复用文件、资源、依赖检查。旧私有 schema2 普通文件摘要明确为空，不补写、也不称整份 verify_manifest 通过。
    from manifest_files import check_artifacts
    from manifest_verify import no_duplicate_keys
    from resource_manifest import validate_resources
    from runtime_dependencies import validate_runtime_dependencies

    manifest = dist / "ryupy-artifact.json"
    data = json.loads(manifest.read_bytes(), object_pairs_hook=no_duplicate_keys)
    assert data["kind"] == "ryupy-native-aot-artifact" and data["schema_version"] == 2
    assert "application_layout" not in data and not data["resources"]
    assert data["target"] == {"rid": "linux-x64", "architecture": "x64", "native_format": "ELF"}
    assert data["toolchain"] == {"sdk_version": sdk, "target_framework_major": 10}
    assert data["compiler"]["options"]["instance_modules"] == ["subject"]
    names = ["__main__", "keeper", "pause", "subject"]
    assert data["entry"]["module_id"] == 0
    assert [(s["module_id"], s["module_name"], s["logical_source"]) for s in data["sources"]] == [
        (i, n, "modules/" + n + ".py" if i else "entry/main.py") for i, n in enumerate(names)]
    assert all(s["compiled_text_sha256"] == "" for s in data["sources"])
    assert [(r["id"], r["name"]) for r in data["modules"]] == list(enumerate(names))
    assert [r["name"] for r in data["modules"] if r["environment_reason"] == "explicit-instance"] == ["subject"]
    assert sorted(s["module_name"] for s in data["module_locations"]) == names[1:]
    validate_resources(data)
    assert data["build_inputs"] == [
        {"relative_path": file, "role": role, "sha256": "", "size": src.stat().st_size}
        for file, role, src in [("managed-entry.dll", "compiled_managed_input", pe),
                                ("RyuPy.Runtime.dll", "runtime_managed_input", rt)]]
    entries = data["artifacts"]
    validate_runtime_dependencies(entries, "linux-x64")
    assert [a["relative_path"] for a in entries if a["role"] == "native_executable"] == ["main"]
    files = check_artifacts(dist, entries, manifest.name, allow_omitted=True)
    assert all(not any(t in os.fsencode(p).lower() for t in DENY) and
               Path(p).suffix.lower() not in (".py", ".pyd", ".pyo", ".pyc", ".pyz", ".dll", ".zip")
               for p in files)
    shutil.copyfile(manifest, X / "pack-input.json")
    return {name: sha(file) for name, file in files.items()}


def sites(official, digest):
    report = json.loads(official.read_bytes())
    assert report["arm"] == "on" and report["sha256"] == digest
    calls = report["result"]["Calls"]
    assert len(calls) == 10
    return [(r["Method"], r["Kind"], r["Owned"]) for r in calls]


def qualify():
    sys.path.insert(0, str(Path("tests/aot").resolve(strict=True)))
    from manifest_verify import read_sdk_version, image_header

    release = ROOT / "release"
    package = release / "main.onefile"
    launcher = package / "main"
    assert not package.is_symlink() and list(package.iterdir()) == [launcher]
    attempt, = (release / "main.build").glob("attempt-*")
    pe, rt = attempt / "main.dll", attempt / "RyuPy.Runtime.dll"
    log = (X / "build.err").read_text().splitlines()
    assert [v for v in log if v.startswith(("CIL 中间产物：", "已生成 "))] == [
        "CIL 中间产物：" + str(pe), "已生成 " + str(launcher)], log[-8:]
    assert sha(rt) == (E / "on/toolchain.sha256").read_text().splitlines()[1].split()[0]
    assert sites(X / "official.json", sha(pe)) == sites(E / "on/official.json",
                                                       (E / "on/pe.sha256").read_text().split()[0])
    host, = attempt.glob("ryupy-aot-*/host")
    project = host / "Host.csproj"
    xml = ET.parse(project)
    assert xml.findtext("./PropertyGroup/PublishAot") == "true"
    assert (host / "Program.cs").read_text() == STATIC
    assert refs_ok([Path(n.text) for n in xml.findall("./ItemGroup/Reference/HintPath")], pe, rt)
    sdk = read_sdk_version(host / "sdk.version")
    assert sdk == "10.0.404"
    rsp, = host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    assert not any(t in rsp.read_bytes().lower() for t in DENY)
    lines = rsp.read_text(encoding="utf-8-sig").splitlines()
    refs = [Path(v[3:].strip('"')) for v in lines if v.startswith("-r:")]
    assert refs_ok(refs, pe, rt)
    for bad in [refs + [pe], [p for p in refs if p != rt], [X / pe.name if p == pe else p for p in refs]]:
        assert not refs_ok(bad, pe, rt)
    name = xml.findtext("./PropertyGroup/AssemblyName")
    assert name.startswith("RyuPyAotHost_")
    main, = [host / v.strip('"') for v in lines if not v.startswith("-") and v.strip('"').endswith(".dll")]
    assert main.name == name + ".dll" and main.resolve().is_relative_to(host)
    for f in [project, host / "Program.cs", rsp]:
        shutil.copy2(f, X)
    dist = release / "main.dist"
    inputs = payload(dist, pe, rt, sdk)
    for tag, file in (("outer", launcher), ("inner", dist / "main")):
        image_header(file, "linux-x64")
        elf = subprocess.check_output(["readelf", "-d", file], env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
        (X / (tag + ".dynamic")).write_bytes(elf)
        assert b"(NEEDED)" in elf and not any(t in elf.lower() for t in DENY)
    proof = dict(pack=inputs, shipped=sha(launcher), host=sha(main), project=sha(project),
                 rsp=sha(rsp), pe=sha(pe), runtime=sha(rt))
    (X / "bytes.json").write_text(json.dumps(proof, sort_keys=True))
    package.rename(MOVED)


def loaders(outer, pid, child):
    found = {}
    for trace in X.glob("loader.*"):
        raw = trace.read_bytes()
        assert not any(t in raw.lower() for t in DENY)
        owner = trace.suffix[1:]
        assert owner.isdecimal()
        rows = []
        for line in raw.splitlines():
            prefix, _, text = line.strip().partition(b":")
            for key in (b"initialize program: ", b"transferring control: "):
                if text.strip().startswith(key):
                    assert prefix == owner.encode()
                    rows.append((key, os.fsdecode(text.strip()[len(key):])))
        assert [k for k, _ in rows] == [b"initialize program: ", b"transferring control: "]
        assert rows[0][1] == rows[1][1]
        found[owner] = rows[0][1]
    assert len(found) == 2 and found[str(pid)] == str(outer)
    assert [v for k, v in found.items() if k != str(pid)] == [str(child)]
    return found


def execute(observed):
    assert all(not (ROOT / d).exists() for d in ["src", "candidate", "review", "release", "retired"])
    proof = json.loads((X / "bytes.json").read_bytes())
    outer = MOVED / "main"
    assert list(MOVED.iterdir()) == [outer] and sha(outer) == proof["shipped"]
    tag = "loader" if observed else "clean"
    work = ROOT / ("work-" + tag)
    work.mkdir()
    env = {"PATH": "", "HOME": str(work), "TMPDIR": str(work), "LC_ALL": "C.UTF-8"}
    if observed:
        env.update(LD_DEBUG="libs", LD_DEBUG_OUTPUT=str(X / "loader"))
    out, err = X / (tag + "-stdout"), X / (tag + "-stderr")
    # 保持同一路径解包文件的只读 fd 直至回收后读取；不是对恶意并发替换的防御证明。
    fd = None
    with out.open("wb") as stdout, err.open("wb") as stderr:
        with subprocess.Popen([outer], cwd=work, env=env, stdout=stdout, stderr=stderr) as proc:
            try:
                deadline = time.monotonic() + 45
                while observed and time.monotonic() < deadline and proc.poll() is None:
                    for child in work.glob("ryupy-onefile-*/main"):
                        try:
                            fd = os.open(child, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                            break
                        except FileNotFoundError:
                            pass
                    if fd is not None:
                        break
                    time.sleep(0.001)
                proc.wait(timeout=max(0.1, deadline - time.monotonic()))
            except BaseException:
                proc.kill()
                if fd is not None:
                    os.close(fd)
                raise
    if observed:
        assert fd is not None, "no live child image observed"
        with os.fdopen(fd, "rb") as file:
            assert stat.S_ISREG(os.fstat(file.fileno()).st_mode)
            digest = sha256(file.read()).hexdigest()
        programs = loaders(outer, proc.pid, child)
        (X / "observed.json").write_text(json.dumps(dict(programs=programs, inner=digest), ensure_ascii=False))
        assert digest == proof["pack"]["main"] and not child.parent.exists()
    (X / (tag + "-code")).write_text(str(proc.returncode))
    assert not list(work.glob("ryupy-onefile-*"))
    assert proc.returncode == 0 and not err.stat().st_size
    assert out.read_bytes() == (E / "cp.3.12.13").read_bytes() == (E / "cp.3.9.25").read_bytes()


if __name__ == "__main__":
    mode, root, log = sys.argv[1:]
    ROOT, E = Path(root).resolve(strict=True), Path(log).resolve(strict=True)
    X, MOVED = E / "onefile", ROOT / "原生 单件"
    assert __debug__
    if mode == "qualify":
        qualify()
    elif mode in ("clean", "observe"):
        execute(mode == "observe")
    else:
        raise ValueError(mode)
