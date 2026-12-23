"""Linux x64 实验宿主的直接静态链接，不执行 Assembly.LoadFrom，不是产品 OneFile。"""
from pathlib import Path
from copy import deepcopy
from locked import restore
import json
import os
import shutil
import subprocess
import sys
from gate import BIN, HERE, OUT, LIB, check, digest, extract


def publish(key, runtime, pe):
    work = OUT / ("build-" + key)
    work.mkdir()
    primary = OUT / runtime / "RyuPy.Runtime.dll"
    baseline = OUT / "baseline"
    source = (HERE / "Program.cs").read_text()
    start = source.index("    // 仅 JIT：")
    end = source.index("\n}", start)
    direct = '''    Snapshot("pre-entry");
    Environment.ExitCode = target::RyuPy.Generated.Module.Main(Array.Empty<string>());
    Snapshot("post-entry");'''
    body = "extern alias target;\n" + source[:start] + direct + source[end:]
    check("Assembly.Load" not in body, "unexpected loader")
    (work / "Program.cs").write_text(body.replace("using System.Reflection;", ""))
    shutil.copy(HERE / "Symbol.cs", work)
    project = work / "Host.csproj"
    project.write_text(f'''<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup>
<TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<AssemblyName>RyuPy.CPython.Tests</AssemblyName><Nullable>enable</Nullable>
<PublishAot>true</PublishAot><CppCompilerAndLinker>gcc</CppCompilerAndLinker>
<IlcOptimizationPreference>Size</IlcOptimizationPreference><IlcSingleThreaded>true</IlcSingleThreaded>
</PropertyGroup>
<ItemGroup>
<Reference Include="{primary}"/>
<Reference Include="{baseline}/RyuPy.CPython.dll"/>
<Reference Include="{baseline}/Microsoft.Data.Sqlite.dll"/>
<Reference Include="{baseline}/SQLitePCLRaw.*.dll"/>
<Reference Include="{pe}" Aliases="target"/>
</ItemGroup>
</Project>''')
    publish_to = OUT / ("elf-" + key)
    inputs = {p: digest(p) for p in (pe, primary, baseline / "RyuPy.CPython.dll")}
    env = restore(project)
    subprocess.run(["dotnet", "publish", project, "--no-restore", "-c", "Release", "-m:1", "-r", "linux-x64",
                    "-p:UseSharedCompilation=false", "-o", publish_to], cwd=work, env=env, check=True)
    check(all(digest(path) == h for path, h in inputs.items()), "input changed during publish")
    return receipt(work, publish_to, pe, primary, baseline / "RyuPy.CPython.dll")


def receipt(work, publish_to, pe, primary, bridge):
    rsp, = work.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    inputs = [Path(x[3:]) for x in rsp.read_text(encoding="utf-8-sig").splitlines() if x.startswith("-r:")]
    for expected in (pe, primary, bridge):
        matches = [path for path in inputs if path.name == expected.name]
        check(matches == [expected], "wrong or ambiguous ILC input: " + expected.name)
    check(not any(x.name in ("click_sample.dll", "wrapped.dll") and x != pe for x in inputs),
          "mixed entry assemblies")
    exe = publish_to / "RyuPy.CPython.Tests"
    check(exe.read_bytes()[:4] == b"\x7fELF", "not ELF")
    print("ilc", digest(rsp), "pe", digest(pe), "runtime", digest(primary), "elf", digest(exe), flush=True)
    return exe


def stage(pbs, dest):
    stage = dest.with_name("before-move")
    lib = stage / "python/lib"
    lib.mkdir(parents=True)
    shutil.copy(pbs / "lib/libpython3.12.so.1.0", lib)
    check(digest(lib / "libpython3.12.so.1.0") == LIB, "libpython")
    shutil.copytree(pbs / "lib/python3.12", lib / "python3.12", ignore=shutil.ignore_patterns(
        "site-packages", "__pycache__", "*.pyc", "ensurepip"))
    shutil.copy(OUT / "shim/libryupy_cpython.so", stage)
    shutil.copy(OUT / "layout.so", stage)
    cfg = dict(schema=1, python_version="3.12.13", development=False, home="python",
               library="python/lib/libpython3.12.so.1.0", shim="libryupy_cpython.so",
               search_paths=["python/lib/python3.12", "python/lib/python3.12/lib-dynload"],
               modules=[], container_transfer="proxy")
    (stage / "host.json").write_text(json.dumps(cfg))
    return stage


def run(dest, key, oracle, mode="utf8", error=None):
    tag = key + "-" + mode
    report = OUT / (tag + ".aot.json")
    phases = OUT / (tag + ".aot.phases")
    env = dict(PATH="/nonexistent", PYTHONHOME="/missing", PYTHONPATH="/missing",
               LC_ALL="C.UTF-8", RYUPY_CPYTHON_NATIVE_METHODS="1",
               RYUPY_CPYTHON_EXECUTION_AUDIT="1", RYUPY_CPYTHON_REPORT=str(report))
    binary = dest / key
    proc = subprocess.run([binary, dest / "host.json", key, mode, phases], cwd=dest,
                          env=env, capture_output=True)
    (OUT / (tag + ".aot.out")).write_bytes(proc.stdout)
    (OUT / (tag + ".aot.err")).write_bytes(proc.stderr)
    if error:
        check(proc.returncode == 1 and error in proc.stderr and not proc.stdout, (tag, proc.stderr[:1500]))
    else:
        check(proc.returncode == 0 and not proc.stderr and proc.stdout == oracle, (tag, proc.stderr[:1500]))
    r = json.loads(report.read_text())
    validate(r, dest, key, tag, error)
    if not error:
        controls(r, dest, key, tag)
    a = r["execution_audit"]
    print(tag, proc.returncode, digest(binary), a["startup_frames"], a["runtime_frames"], flush=True)


def reject(fn, expected):
    try:
        fn()
    except ValueError as exc:
        check(str(exc) == expected, (str(exc), expected))
        return
    raise AssertionError(("negative control accepted", expected))


def controls(r, dest, key, tag):
    # 修改的是独立报告副本，不能当作真实宿主发生了泄漏。
    for field, bad, message in [
        ("state", "closing", tag), ("handles", 1, tag), ("active_leases", 1, tag),
        ("managed_roots", 1, tag), ("late_releases", 1, tag), ("pending_releases", 1, tag),
        ("shim_library", "/ambient/libryupy_cpython.so", "shim"),
        ("python_library", "/ambient/libpython3.12.so.1.0", "library")
    ]:
        copy = deepcopy(r)
        copy[field] = bad
        reject(lambda: validate(copy, dest, key, tag, None), message)
    for field in ("dropped_frames", "coverage_failures", "shutdown_frames"):
        copy = deepcopy(r)
        copy["execution_audit"][field] = 1
        reject(lambda: validate(copy, dest, key, tag, None), tag)
    print("report controls", key, 11, flush=True)


def validate(r, dest, key, tag, error):
    a = r["execution_audit"]
    check(r["python_library"] == str(dest / "python/lib/libpython3.12.so.1.0"), "library")
    check(r["shim_library"] == str(dest / "libryupy_cpython.so"), "shim")
    check(r["state"] == "closed" and all(not r[k] for k in
          ("active_leases", "handles", "pending_releases", "late_releases", "managed_roots")), tag)
    check(not r["synchronization_failure"] and all(not r["call_carriers"][k] for k in
          ("native_live", "native_calls", "managed_handles", "code_origin_active")), tag)
    check(not a["coverage_failures"] and not a["dropped_frames"] and not a["shutdown_frames"], tag)
    check(set(r["module_paths"]) == {"encodings", "encodings.aliases", "encodings.utf_8"}, tag)
    check(all(Path(v).resolve().is_relative_to((dest / "python").resolve()) for v in r["module_paths"].values()), tag)
    check(a["hook_installed"] and a["finalized"] and not a["complete"] and not a["startup_complete"], tag)
    if not error:
        check(a["runtime_frames"] == (10 if key == "wrapped" else 0), tag)
        calls = {(x["file"], x["qualname"], x["first_line"], x["calls"]) for x in a["frames"]
                 if x["phase"] == "runtime"}
        helpers = {"BufferedIncrementalDecoder.__init__": 309, "IncrementalDecoder.__init__": 260,
                   "IncrementalEncoder.__init__": 186, "BufferedIncrementalDecoder.reset": 327,
                   "IncrementalDecoder.reset": 276}
        check(calls == ({("<frozen codecs>", f, n, 2) for f, n in helpers.items()}
                        if key == "wrapped" else set()), calls)
    else:
        check(a["runtime_frames"] == 0, tag)


def emit(cli, archive):
    # JIT PE 没有 AOT 专用 PrepareSiblingClass 凭据；必须由编译器在 aot_locations 下重新发射。
    src = OUT / "aot-source"
    extract(archive, src)
    env = dict(os.environ, RYUPY_RUNTIME_DIR=str(OUT / "baseline"))
    app = {}
    for key in ("click_sample", "wrapped"):
        output = OUT / ("standalone-" + key)
        subprocess.run([cli, key + ".py", "--native", "--mode", "standalone", "-o", output],
                       cwd=src, env=env, check=True)
        pe, = (output / (key + ".build")).glob("attempt-*/" + key + ".dll")
        check(digest(pe) != digest(BIN / pe.name), "JIT PE used as static input")
        app[key] = pe
    shutil.rmtree(src)
    return app


def preflight(key, runtime, pe, oracle):
    # 独立进程切换 RuntimeFeature，同输入区分静态发射错误和桥接错误；不代替真 AOT。
    config = json.loads((BIN / "RyuPy.CPython.Tests.runtimeconfig.json").read_text())
    config["runtimeOptions"]["configProperties"] = {
        "System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported": False}
    off = OUT / "dynamic-off.runtimeconfig.json"
    off.write_text(json.dumps(config))
    # Assembly.LoadFrom 可能优先装载宿主目录中同名程序集，两个分支必须各自独占目录。
    probe = OUT / ("off-" + key)
    probe.mkdir()
    for path in (OUT / "baseline").glob("*.dll"):
        shutil.copy(path, probe)
    shutil.copy(OUT / "layout.so", probe)
    shutil.copy(OUT / runtime / "RyuPy.Runtime.dll", probe)
    shutil.copy(OUT / "E/RyuPy.CPython.Tests.dll", probe)
    env = dict(os.environ, RYUPY_CPYTHON_NATIVE_METHODS="1", RYUPY_CPYTHON_EXECUTION_AUDIT="1")
    for tag, chosen in [("jit", BIN / (key + ".dll")), ("static", pe)]:
        prefix = key + "-off-" + tag
        env["RYUPY_CPYTHON_REPORT"] = str(OUT / (prefix + ".json"))
        staged = probe / chosen.name
        shutil.copy(chosen, staged)
        check(digest(staged) == digest(chosen), "unexpected preflight input")
        cmd = ["dotnet", "exec", "--runtimeconfig", off, "RyuPy.CPython.Tests.dll",
               BIN / "host.json", staged, "utf8", OUT / (prefix + ".phases")]
        r = subprocess.run(cmd, cwd=probe, env=env, capture_output=True)
        (OUT / (prefix + ".out")).write_bytes(r.stdout)
        (OUT / (prefix + ".err")).write_bytes(r.stderr)
        if tag == "jit":
            check(r.returncode == 1 and not r.stdout and b"outside the sequence ABC contract" in r.stderr,
                  (key, tag, r.stderr[:500]))
        else:
            check(not r.returncode and not r.stderr and r.stdout == oracle, (key, tag, r.stderr[:500]))
        print(prefix, digest(chosen), r.returncode, flush=True)
    # 对外声称要载入源路径的 PE，实际路径须一致；仅同名、乃至字节相同都不行。
    shadow = probe / "stale"
    shadow.mkdir()
    shutil.copy(pe, shadow)
    env["RYUPY_CPYTHON_REPORT"] = str(OUT / (key + "-off-stale.json"))
    cmd[-3] = shadow / pe.name
    cmd[-1] = OUT / (key + "-off-stale.phases")
    # 显式要求先载入一份程序集，以便稳定重现同名抢占，不依赖文件解析顺序。
    env["IO_TEST_PRELOAD"] = "1"
    r = subprocess.run(cmd, cwd=probe, env=env, capture_output=True)
    check(r.returncode != 0 and not r.stdout and b"another assembly shadowed the requested PE" in r.stderr,
          (key, "same-name guard", r.stderr[:500]))
    print(key, "same-name guard", r.returncode, flush=True)


if __name__ == "__main__":
    cli, pbs, archive = map(Path, sys.argv[1:])
    static = emit(cli, archive)
    target = OUT / "静态 迁移"
    root = stage(pbs, target)
    for name, variant in [("click_sample", "baseline"), ("wrapped", "binary")]:
        preflight(name, variant, static[name], (OUT / (name + ".expected")).read_bytes())
        shutil.copy(publish(name, variant, static[name]), root / name)
        # 将真 ILC 响应逐一与 JIT PE 及另一应用的真实静态 PE 比较，两者均应拒绝。
        for bad in (BIN / static[name].name, static["wrapped" if name == "click_sample" else "click_sample"]):
            reject(lambda: receipt(OUT / ("build-" + name), OUT / ("elf-" + name),
                                   bad, OUT / variant / "RyuPy.Runtime.dll",
                                   OUT / "baseline/RyuPy.CPython.dll"),
                   "wrong or ambiguous ILC input: " + bad.name)
        print(name, "wrong PE controls", 2, flush=True)
    check(not list(root.rglob("*.dll")) and not (OUT / "input").exists()
          and not (OUT / "aot-source").exists(), "managed or source dependency")
    root.rename(target)
    for name in ("click_sample", "wrapped"):
        run(target, name, (OUT / (name + ".expected")).read_bytes())
        run(target, name, b"", "none", b"runtime bases currently require an ordinary user class")
    run(target, "click_sample", b"", "root", b"module 'codecs' has no attribute 'lookup'")
