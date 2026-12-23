"""独立双发布，仅比较原始 str.encode 入口；不计入固定项目或性能结果。"""
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_projects_onefile as gate
from application_layout import application_layout
from manifest_verify import read_sdk_version, verify_manifest
from native_evidence import snapshot

SOURCE = gate.ROOT / "tests/fixtures/str_encode/protocol.py"
INPUT = "312223897ee9286970b02a3144e5df3ffda5422646e078751bc4bd1646614fb2"
DENY = (b"libpython", b"ryupy.cpython", b"ryupy-cpython", b"cpython-provider", b"libryupy_cpython",
        b"libcoreclr", b"libhostfxr", b"libhostpolicy", b"libclrjit")
STATIC = ("internal static class Program { private static int Main(string[] args) => "
          "global::RyuPy.Generated.Module.Main(args); }\n")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def run(cmd, cwd, env, proof, label, seconds=60):
    result = gate.run_process(cmd, cwd, env, proof / label, seconds, proof, check=False)
    out, err = gate.streams(proof, label)
    gate.write_json(proof / (label + ".json"), dict(result, **{
        ext + "_sha256": gate.sha256(proof / f"{label}.{ext}") for ext in ("stdout", "stderr")}))
    check(not result["failure"] and result["raw_streams_complete"] and result["exit"] == 0,
          (label, result, err[-1200:]))
    return out, err


def oracle(cp39, proof):
    clean = dict(PATH="", LC_ALL="C.UTF-8")
    cases = []
    for python, key in ((cp39, "cp39"), (sys.executable, "cp312")):
        with tempfile.TemporaryDirectory() as cwd:
            cases.append(run([python, "-IBS", SOURCE], cwd, clean, proof, key))
    out, err = cases[0]
    check(cases[0] == cases[1] and not err and len(out.splitlines()) == 143
          and out.endswith(b"encoding.protocol.complete\n"), "双 CPython 对照无效")
    return cases[0]


def receipt(dest, mode, log, runtime, proof):
    shell = mode == "onefile"
    exe = gate.verified_native(dest, SimpleNamespace(name="protocol"), log, mode=mode)
    dist = dest / "protocol.dist"
    layout = application_layout(dist, require_canonical=not shell)
    package = dest / "protocol.onefile" if shell else dist
    check(exe == package / "protocol" and layout.canonical != shell, "产物布局错误")
    if shell:
        check(list(package.iterdir()) == [exe], "单文件有旁件")
    else:
        check(not (dest / "protocol.onefile").exists(), "目录发布不应有单文件")
    attempt, = (dest / "protocol.build").glob("attempt-*")
    host, = attempt.glob("ryupy-aot-*/host")
    rsp, = host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    project, program = host / "Host.csproj", host / "Program.cs"
    pe, rt = attempt / "protocol.dll", attempt / "RyuPy.Runtime.dll"
    check([line for line in log.decode().splitlines() if line.startswith("CIL 中间产物：")]
          == [f"CIL 中间产物：{pe}"] and gate.sha256(rt) == runtime, "PE 或 Runtime 不同源")
    sdk = read_sdk_version(host / "sdk.version")
    xml = ET.parse(project)
    check(sdk == "10.0.403" and xml.findtext("./PropertyGroup/PublishAot") == "true"
          and program.read_text() == STATIC, "非固定 SDK 的直接静态入口")
    data = verify_manifest(dist, dist / "protocol", "linux-x64", sdk, expected_instance_modules=())
    check([(s["module_name"], s["logical_source"]) for s in data["sources"]]
          == [("__main__", "entry/protocol.py")], "来源模块不符")
    lines = rsp.read_text(encoding="utf-8-sig").splitlines()
    main, = [host / s.strip('"') for s in lines if not s.startswith("-") and s.strip('"').endswith(".dll")]
    check(main.name == xml.findtext("./PropertyGroup/AssemblyName") + ".dll"
          and main.resolve(strict=True).is_relative_to(host), "宿主 PE 身份不符")
    refs = [Path(s[3:].strip('"')) for s in lines if s.startswith("-r:")]
    response = rsp.read_bytes().lower()
    check(not any(tag in response for tag in DENY), "ILC 含回退依赖")
    # 生产清单可不填摘要；核对物理实参后，另在本轮独立存证。
    for path, role in ((pe, "compiled_managed_input"), (rt, "runtime_managed_input")):
        row, = [r for r in data["build_inputs"] if r["role"] == role]
        check([p for p in refs if p.name == path.name] == [path] and not path.is_symlink()
              and row["size"] == path.stat().st_size and row["sha256"] in ("", gate.sha256(path)), role)
    files = snapshot(dist)[0]
    for name in files:
        check(Path(name).suffix.lower() not in {".py", ".pyc", ".pyo", ".dll", ".zip", ".pyz"}
              and not any(tag in os.fsencode(name).lower() for tag in DENY), name)
    inputs = (pe, rt, main, project, program, rsp, host / "sdk.version", layout.manifest)
    for p in (pe, rt, main):
        with p.open("rb") as stream:
            check(stream.read(2) == b"MZ", p)
    for p in inputs:
        shutil.copy2(p, proof / p.name)
        check(gate.sha256(proof / p.name) == gate.sha256(p), p)
    shipped = snapshot(package)[0] if shell else files
    gate.write_json(proof / "product.json", dict(mode=mode, sdk=sdk, dist=files, shipped=shipped,
                    inputs={p.name: gate.sha256(p) for p in inputs}))
    return package, shipped


def publish(cli, runtime, mode, proof, expected):
    with tempfile.TemporaryDirectory(dir=proof.parent.parent) as temporary:
        root = Path(temporary).resolve()
        stage = root / "stage"
        stage.mkdir()
        entry, dest = stage / SOURCE.name, stage / "release"
        shutil.copyfile(SOURCE, entry)
        check(gate.sha256(entry) == INPUT, "输入复制失败")
        env = {k: os.environ[k] for k in ("PATH", "HOME", "DOTNET_ROOT") if k in os.environ}
        env.update(TMPDIR=str(stage), LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
                   DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
        flag = "--onefile" if mode == "onefile" else "--aot"
        _, log = run([cli, "--native", "build", entry, flag, "-o", dest], stage, env, proof, "build", 720)
        check(gate.sha256(entry) == INPUT, "原始输入被更改")
        package, shipped = receipt(dest, mode, log, runtime, proof)
        saved = package.rename(root / "sealed")
        shutil.rmtree(stage)
        check(not stage.exists() and list(root.iterdir()) == [saved], "原输入或构建树残留")
        target = saved.rename(root / "独立 搬迁")
        # 独立的加载器观察不替代干净运行；不从动态日志推论静态链接或一般依赖闭包。
        for key in ("clean", "observe"):
            cwd = root / key
            cwd.mkdir()
            clean = dict(PATH="", LC_ALL="C.UTF-8", HOME=str(cwd), TMPDIR=str(cwd),
                         DOTNET_ROOT="/absent", PYTHONHOME="/absent", PYTHONPATH="/absent")
            if key == "observe":
                clean.update(LD_DEBUG="libs,files", LD_DEBUG_OUTPUT=str(proof / "loader"))
            check(snapshot(target)[0] == shipped, "搬迁字节不符")
            check(run([target / "protocol"], cwd, clean, proof, key) == expected, (mode, key))
            check(not list(cwd.iterdir()) and snapshot(target)[0] == shipped, "运行后残留或产物改变")
        logs = [p for p in proof.glob("loader.*") if p.suffix[1:].isdigit()]
        check(len(logs) == (2 if mode == "onefile" else 1), "加载器证据数量不符")
        starts = []
        for log in logs:
            raw = log.read_bytes()
            start, = [line.split(b"transferring control:", 1)[1].strip()
                      for line in raw.splitlines() if b"transferring control:" in line]
            starts.append(Path(os.fsdecode(start)))
            check(b"libc.so" in raw and not any(tag in raw.lower() for tag in DENY), log)
        starts.remove(target / "protocol")
        if mode == "onefile":
            inner, = starts
            check(inner.name == "protocol" and inner.parent.parent == cwd
                  and inner.parent.name.startswith("ryupy-onefile-"), "缺少解包入口记录")
        gate.write_json(proof / "relocation.json", dict(stage_removed=True, stage=str(stage),
                        moved=str(target), loader={p.name: gate.sha256(p) for p in logs}))
        print(mode, gate.sha256(proof / "clean.stdout"), "移除输入及原构建目录后逐字节一致", flush=True)


def main():
    cp39, out = (Path(s).resolve() for s in sys.argv[1:])
    check(not out.is_relative_to(gate.ROOT) and gate.host_rid() == "linux-x64", "需仓库外的 Linux x64")
    cli = gate.ROOT / "target/release/ryupy"
    rt, = cli.parent.glob("build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
    files = dict(source=SOURCE, cli=cli, runtime=rt, cp39=cp39, cp312=Path(sys.executable).resolve())
    tools = {key: gate.sha256(p) for key, p in files.items()}
    check(tools["source"] == INPUT, "原始入口不符")
    proof = out / "encode" / "evidence"
    proof.mkdir(parents=True)
    gate.write_json(proof / "inputs.json", dict(head=os.environ["GITHUB_SHA"], sha256=tools))
    expected = oracle(cp39, proof)
    for mode in ("standalone", "onefile"):
        evidence = out / ("encode-" + mode) / "evidence"
        evidence.mkdir(parents=True)
        publish(cli, tools["runtime"], mode, evidence, expected)
        check(all(gate.sha256(p) == tools[k] for k, p in files.items()), "输入或工具被更改")
    gate.write_json(proof / "complete.json", {"both_relocated": True})


if __name__ == "__main__":
    main()
