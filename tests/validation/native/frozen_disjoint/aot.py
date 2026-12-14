"""Linux x64：独立发布目录/OneFile；证明实际 ILC 输入，再删源、搬迁并观察动态加载。"""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[2]
sys.path[:0] = [str(HERE), str(TESTS), str(TESTS / "aot")]
from check import digest, fixtures, run
from benchlib.artifact import verified_native
from manifest_verify import verify_manifest
from application_layout import application_layout

loader = runpy.run_path(str(TESTS / "aot/ordinary_mi/view_gate.py"))["verify_clean_loader"]
STEM = "frozen_contract"
DENY = (b"libpython", b"ryupy.cpython", b"cpython-provider", b"libryupy_cpython",
        b"libcoreclr", b"libhostfxr", b"libhostpolicy")


def prepare(work, archives, py39, py312):
    fixtures(archives, work)
    parts = ["probe", "markdown_test", "tomli_test", "tabulate_test"]
    entry = work / (STEM + ".py")
    entry.write_text("".join(f"import {module}\n" for module in parts), encoding="utf-8")
    expected = []
    for py, version in ((py39, (3, 9, 25)), (py312, (3, 12, 13))):
        script = (f"import sys; assert sys.version_info[:3] == {version};"
                  "sys.path.insert(0,'.');exec(open(sys.argv[1],'rb').read())")
        def oracle(path):
            return run([py, "-IBS", "-c", script, path], work)
        combined = oracle(entry.name)
        assert combined and combined == b"".join(oracle(name + ".py") for name in parts)
        expected.append(combined)
    assert expected[0] == expected[1]
    return entry, expected[0], set(parts) | {
        "__main__", "tomli", "tomli._re", "tomli._types", "tomli._parser"}


def inspect(out, mode, log, runtime, modules, proof):
    exe = verified_native(out, SimpleNamespace(name=STEM), log, mode=mode)
    dist = out / (STEM + ".dist")
    data = verify_manifest(dist, dist / STEM, "linux-x64", "10.0.404", expected_instance_modules=())
    for section, key in (("modules", "name"), ("sources", "module_name")):
        assert sorted(row[key] for row in data[section]) == sorted(modules), data[section]
    attempt, = (out / (STEM + ".build")).glob("attempt-*")
    pe = attempt / (STEM + ".dll")
    dll = attempt / "RyuPy.Runtime.dll"
    emitted = [Path(line.split("：", 1)[1]) for line in log.decode().splitlines()
               if line.startswith("CIL 中间产物：")]
    assert emitted == [pe] and dll.read_bytes() == runtime.read_bytes()
    host, = attempt.glob("ryupy-aot-*/host")
    project = host / "Host.csproj"
    assert ET.parse(project).findtext("./PropertyGroup/PublishAot") == "true"
    assert "global::RyuPy.Generated.Module.Main(args)" in (host / "Program.cs").read_text()
    rsp, = host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    refs = [Path(line[3:].strip('"')) for line in rsp.read_text(encoding="utf-8-sig").splitlines()
            if line.startswith("-r:")]
    assert not any(bad in rsp.read_bytes().lower() for bad in DENY[:4])
    for role, path in (("compiled_managed_input", pe), ("runtime_managed_input", dll)):
        assert [r for r in refs if r.name == path.name] == [path] and not path.is_symlink()
        row, = [item for item in data["build_inputs"] if item["role"] == role]
        assert row["size"] == path.stat().st_size and row["sha256"] in ("", digest(path.read_bytes()))
    for path in dist.rglob("*"):
        assert not path.is_symlink() and path.suffix.lower() not in {".py", ".pyc", ".pyo", ".dll", ".zip", ".pyz"}
        assert not any(bad in os.fsencode(path.name).lower() for bad in DENY)
    for binary in {dist / STEM, exe}:
        table = subprocess.check_output(["readelf", "-d", binary], timeout=30,
                                        env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
        assert b"(NEEDED)" in table and not any(bad in table.lower() for bad in DENY)
        (proof / (binary.parent.name + ".dynamic")).write_bytes(table)
    if mode == "onefile":
        assert list(exe.parent.iterdir()) == [exe] and exe.read_bytes() != (dist / STEM).read_bytes()
    for path in (project, host / "Program.cs", rsp, application_layout(dist).manifest):
        shutil.copy2(path, proof)
    for path in (pe, dll, rsp, dist / STEM, exe):
        print(path.relative_to(out), digest(path.read_bytes()), flush=True)
    return exe


def main(mode, cli, py39, py312, archives, runtime, proof):
    if not __debug__ or mode not in ("standalone", "onefile") or "RYUPY_RUNTIME_DIR" in os.environ:
        raise ValueError("必须使用默认内嵌运行时，并启用断言")
    with TemporaryDirectory(prefix="frozen-native-") as temp:
        root = Path(temp)
        target = root / "搬迁 目标"
        with TemporaryDirectory(dir=root) as stage:
            work = Path(stage)
            entry, expected, modules = prepare(work, archives, py39, py312)
            sources = {p: digest(p.read_bytes()) for p in work.rglob("*.py")}
            out = work / "release"
            flag = "--onefile" if mode == "onefile" else "--aot"
            proc = subprocess.run([cli, "build", "--native", entry, flag, "-o", out],
                                  cwd=work, timeout=1800, capture_output=True)
            (proof / "build.stderr").write_bytes(proc.stderr)
            if proc.returncode:
                raise RuntimeError((proc.returncode, proc.stderr[-3000:]))
            assert all(digest(p.read_bytes()) == sha for p, sha in sources.items())
            exe = inspect(out, mode, proc.stderr, runtime, modules, proof)
            exe.parent.rename(target)
        assert not work.exists()
        scratch = root / "空 目录"
        scratch.mkdir()
        env = dict(HOME=str(scratch), TMPDIR=str(scratch), PATH="", LC_ALL="C.UTF-8",
                   PYTHONHOME="/invalid", PYTHONPATH="/invalid", DOTNET_ROOT="/invalid")
        actual = run([target / STEM], scratch, env)
        assert actual == expected and not list(scratch.iterdir())
        # 独立观察 glibc 实际加载；不把静态模块清单等同于动态执行覆盖率。
        trace = loader(target / STEM, (expected, b""), standalone=mode == "standalone")
        assert not any(bad in trace.lower() for bad in DENY)
        programs = [line.split(b"transferring control: ", 1)[1].strip()
                    for line in trace.splitlines() if b"transferring control: " in line]
        assert len(programs) == (2 if mode == "onefile" else 1), programs
        assert sum(p.endswith(b"/" + STEM.encode()) for p in programs) == 1, programs
        if mode == "onefile":
            assert any(b"/ryupy-onefile-" in p and p.endswith(b"/" + STEM.encode()) for p in programs)
        (proof / "loader.log").write_bytes(trace)
        (proof / "oracle.stdout").write_bytes(expected)
        (proof / "moved.stdout").write_bytes(actual)
        print(mode, len(actual), digest(actual), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], *(Path(arg).resolve(strict=True) for arg in sys.argv[2:]))
