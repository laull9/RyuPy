"""真实 CLI 目录和单文件验收。每臂独立构建，不以单文件的内部平铺目录充当目录版。"""
from pathlib import Path
import json
import shutil
import subprocess
import sys
from gate import check, digest, extract
from product import OPTION, SAMPLE, execute, inspect


def build(cli, archive, work, mode):
    work.mkdir()
    proof = work / "proof"
    proof.mkdir()
    src = work / "input"
    extract(archive, src)
    entry = SAMPLE + ".py"
    cp = subprocess.run([sys.executable, "-EBS", entry], cwd=src, capture_output=True, check=True)
    check(len(cp.stdout) == 30 and not cp.stderr, "oracle")
    (proof / "oracle.out").write_bytes(cp.stdout)
    options = ["--onefile"] if mode == "onefile" else ["--mode", "standalone"]
    command = [cli, entry, "--native", OPTION, *options, "-o", work / "release"]
    print("cli", digest(cli), "cp", digest(proof / "oracle.out"), flush=True)
    with (proof / "build.log").open("wb") as log:
        subprocess.run(command, cwd=src, stdout=log, stderr=subprocess.STDOUT, check=True)


def verify_inputs(inputs, expected):
    for file in expected:
        check([item for item in inputs if item.name == file.name] == [file], file.name)
        check(file.is_file() and not file.is_symlink(), "ILC input missing")


def receipt(work, proof, flat):
    release = work / "release"
    dist = release / (SAMPLE + ".dist")
    attempt, = (release / (SAMPLE + ".build")).glob("attempt-*")
    payload = dist if flat else dist / "internal"
    pe = attempt / (SAMPLE + ".dll")
    rsp, = attempt.glob("ryupy-aot-*/host/obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    inputs = [Path(x[3:]) for x in rsp.read_text(encoding="utf-8-sig").splitlines() if x.startswith("-r:")]
    files = [pe, attempt / "RyuPy.Runtime.dll", attempt / "RyuPy.CPython.dll"]
    verify_inputs(inputs, files)
    # 只改内存中的证据副本，不能用同名 PE、重复引用或缺失的桥充数。
    for invalid in ([proof / pe.name if item == pe else item for item in inputs],
                    [*inputs, pe], [item for item in inputs if item != files[-1]]):
        try:
            verify_inputs(invalid, files)
        except ValueError:
            pass
        else:
            raise ValueError("false positive ILC input")
    launcher, = attempt.glob("ryupy-aot-*/host/Program.cs")
    check("global::RyuPy.Generated.Module.Main(args)" in launcher.read_text(), "not a static entry")
    check(not any(word in launcher.read_text() for word in ("Activator", "Reflection", "Assembly.Load")), "unexpected dynamic loader")
    manifest = payload / "ryupy-artifact.json"
    data = json.loads(manifest.read_bytes())
    check(data["target"]["rid"] == "linux-x64" and data["kind"] == "ryupy-native-aot-artifact", "target")
    check(data["toolchain"]["sdk_version"] == "10.0.404", data["toolchain"])
    sources = {}
    for entry in data["sources"]:
        module = entry["module_name"]
        path = entry["logical_source"]
        check(path.startswith(("entry/", "modules/")), "source location")
        check(module not in sources, "duplicate source")
        src = work / "input"
        raw = src / (SAMPLE + ".py") if module == "__main__" else src.joinpath(*module.split("."))
        if raw.is_dir():
            raw = raw / "__init__.py"
        elif module != "__main__":
            raw = raw.with_suffix(".py")
        sources[module] = digest(raw)
    check(len(sources) == len(data["modules"]) == 16, "owner count")
    check(set(sources) == {m["name"] for m in data["modules"]}, "MIR owners")
    inspect(dist, sources, proof, attempt=attempt, flat=flat)
    check(not any(dist.rglob("*.dll")), "managed assembly in Linux distribution")
    check(not data["scope"]["native_retention_proven"], "review scope")
    # 产物清单中的历史摘要字段可为空；从真实文件独立计算，不把占位串当作摘要。
    for file, role in zip(files, ("compiled_managed_input", "runtime_managed_input")):
        row, = [i for i in data["build_inputs"] if i["role"] == role]
        check(row["size"] == file.stat().st_size and row["sha256"] in ("", digest(file)), role)
    (proof / "sources.json").write_text(json.dumps(sources, sort_keys=True))
    for f in (rsp, manifest, pe):
        shutil.copy(f, proof)
    files.extend([manifest, rsp, payload / "libryupy_cpython.so", payload / "python/lib/libpython3.12.so.1.0"])
    files.append(dist / SAMPLE)
    if flat:
        files.append(release / (SAMPLE + ".onefile") / SAMPLE)
    for file in files:
        if file.name == SAMPLE:
            with file.open("rb") as stream:
                check(stream.read(4) == b"\x7fELF", "ELF")
    report = {str(file.relative_to(release)): [file.stat().st_size, digest(file)] for file in files}
    (proof / "digests.json").write_text(json.dumps(report, indent=2))
    print("verified", len(files), digest(rsp), digest(files[-1]), flush=True)
    return files[-1].parent


def verify(work, mode):
    shell = mode == "onefile"
    proof = work / "proof"
    source = receipt(work, proof, shell)
    target = work / "移 动" / mode
    target.parent.mkdir()
    source.rename(target)
    if shell:
        check(list(target.iterdir()) == [target / SAMPLE], "unexpected sidecar")
    for name in ("input", "release"):
        shutil.rmtree(work / name)
    scratch = work / "临 时"
    scratch.mkdir()
    expected = (proof / "oracle.out").read_bytes()
    env = dict(PATH="/absent", DOTNET_ROOT="/absent", PYTHONPATH="/absent", PYTHONHOME="/absent",
               TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch), LC_ALL="C.UTF-8")
    p = subprocess.run([target / SAMPLE], cwd=work, env=env, capture_output=True)
    (proof / "plain.out").write_bytes(p.stdout)
    (proof / "plain.err").write_bytes(p.stderr)
    check(p.returncode == 0 and p.stdout == expected and not p.stderr, (p.returncode, p.stderr[:500]))
    check(not list(scratch.iterdir()), "unclean temp")
    execute(target, proof, mode, expected, scratch=scratch, shell=shell)
    if shell:
        return
    cfg = target / "internal/ryupy-cpython.json"
    original = cfg.read_bytes()
    try:
        cfg.write_text(json.dumps({**json.loads(original), "modules": ["sys"]}))
        execute(target, proof, "bad_module", refusal=b"native_interface_policy", scratch=scratch)
    finally:
        cfg.write_bytes(original)
    execute(target, proof, "after_restore", expected, scratch=scratch)


if __name__ == "__main__":
    _, exe, package, output, mode = sys.argv
    check(mode in {"standalone", "onefile"}, mode)
    work = Path(output).resolve()
    build(Path(exe).resolve(), Path(package).resolve(), work, mode)
    verify(work, mode)
