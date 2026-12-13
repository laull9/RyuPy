"""A 为原样、M 仅收敛声明；两臂语义均通过才构建 B。只验 JIT，禁用所有统计。"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import overlay
sys.path.insert(0, str(HERE.parent / "recipe_alloc"))
from paired import DLL, exchange, freeze, measure, read, run, sha

CLI = run.REPO / "target/debug/ryupy"
MARKDOWN = "54f20a68ed9af3645bd1bda68a0aae5961b1b3eb57b457b468794f013e372b93"


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2)


def build(arm, work, out):
    stock = arm == "A"
    root = work / ("stock" if stock else "candidate")
    if arm == "M":
        overlay.apply(root)
    if arm == "B":
        assert read(out / "M.json")["passed"] is True
    count = overlay.verify(root, not stock)
    print("构建", arm, count, flush=True)
    args = ["dotnet", "build", root / overlay.ROOT, "-c", "Release", "-m:1"]
    if arm == "B":
        # 只追加新常量，禁止覆盖默认编译标志或吞掉 codec。
        custom = work / "B.targets"
        custom.write_text("<Project><PropertyGroup><DefineConstants>$(DefineConstants);"
                          "RYUPY_EXPERIMENTAL_SEALED_RECIPES</DefineConstants></PropertyGroup></Project>")
        args.append(f"-p:CustomAfterMicrosoftCommonTargets={custom}")
    result = {}
    for profile in ("out", "codec"):
        directory = work / (profile if stock else profile + "-" + arm)
        assert not directory.exists()
        extra = ["-p:RyuPyNativeCodecFile=true"] if profile == "codec" else []
        subprocess.run([*args, "--artifacts-path", directory, *extra], check=True)
        dll = directory / "bin/RyuPy.Runtime/release" / DLL
        assert dll.is_file() and not dll.is_symlink()
        result[profile] = dll
    assert overlay.verify(root, not stock) == count
    return result


def controls(arm, work, out, profiles):
    host = work / "reader"
    target = host / DLL
    if arm == "A":
        # 独立控制程序集只编译一次，不进入原程序目录。
        project = work / "external"
        project.mkdir()
        shutil.copyfile(HERE / "Check.cs.txt", project / "Check.cs")
        (project / "Check.csproj").write_text(f"""<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<Nullable>enable</Nullable><TreatWarningsAsErrors>true</TreatWarningsAsErrors></PropertyGroup>
<ItemGroup><Reference Include="RyuPy.Runtime"><HintPath>{profiles['out']}</HintPath>
<Private>true</Private></Reference></ItemGroup></Project>""")
        subprocess.run(["dotnet", "build", project, "-c", "Release", "-m:1", "-o", host], check=True)
        for label, exe in (("3.12.13", Path(sys.executable)), ("3.9.25", work.parent / "limit39/bin/python")):
            result = subprocess.run([exe, "-IBS", HERE / "oracle.py"], capture_output=True, check=True)
            assert not result.stderr and result.stdout
            (out / (label + ".txt")).write_bytes(result.stdout)
    expected = (out / "3.12.13.txt").read_bytes()
    assert expected == (out / "3.9.25.txt").read_bytes()
    for kind, dll in profiles.items():
        assert target.stat().st_nlink == 1 and not target.is_symlink()
        shutil.copyfile(dll, target)
        assert sha(target) == sha(dll)
        edges = out / f"{arm}-{kind}.edges.json"
        assert not edges.exists()
        test = subprocess.run(["dotnet", host / "Check.dll", arm, target, edges], capture_output=True, timeout=40)
        (out / f"{arm}-{kind}.txt").write_bytes(test.stdout)
        (out / f"{arm}-{kind}.err").write_bytes(test.stderr)
        assert (test.returncode, test.stdout, test.stderr) == (0, expected, b""), (arm, kind, test.stderr[-1200:])
        assert sha(target) == sha(dll)
        assert read(edges) == ([0, 1, 1, 1] if arm == "B" else [0] * 4)
    return sha(host / "Check.dll")


def batch_check(tag, work, out):
    mode = "cp" if tag == "cp" else "off"
    try:
        subprocess.run([sys.executable, "-IBS", run.TOOLS / "check.py", tag, "64", mode],
                       cwd=work, check=True, timeout=60)
    finally:
        if (work / tag).is_dir():
            shutil.copytree(work / tag, out / tag)
    assert not (out / tag / "probe.json").exists()
    assert (out / tag / "stdout").read_bytes() == (out / "cp/stdout").read_bytes()
    return read(out / tag / "receipt.json")


def stock_batch(work, out):
    entry, paths = run.inputs(work)
    runtime = work / "out/bin/RyuPy.Runtime/release"
    dist = work / "instrumented"  # 原有检查器固定的目录名，无探针
    argv = [str(CLI), "--native", "build", str(entry), "--diagnostic-stages", *paths, "-o", str(dist)]
    with (out / "compile.log").open("xb") as log:
        subprocess.run(argv, cwd=work, check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT,
                       env=dict(os.environ, RYUPY_RUNTIME_DIR=str(runtime)))
    images, sources = run.emitted(dist / "internal", work, runtime, out)
    save(out / "batch.json", dict(argv=argv, cli=sha(CLI), mapped=images, archives=run.ARCHIVES, sources=sources))
    batch_check("cp", work, out)
    shutil.copyfile(work / "vector.json", out / "vector.json")
    return dist, freeze(dist), images


def stock_markdown(work, out):
    # 复用已锁定的双 CP、原入口、codec 关闭反例、目录认证和实载。只保留原 off；
    # 不开观察器。返回已核实的原始载入上下文，以后只替换一个 Runtime。
    src = (measure.HERE / "measure.py").read_text()
    src = overlay.put(src, '    for tag in ("off", "on", "repeat"):', '    for tag in ("off",):')
    end = '    (out / "receipt.json").write_text(json.dumps(receipt, indent=2))'
    src = overlay.put(src, end, end + "\n    return m, exe, app, dll, child, cwd")
    path = work / "stock_md.py"
    path.write_text(src)
    spec = importlib.util.spec_from_file_location("stock_md", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    context = module.markdown(work, out)
    m, exe, app, dll, child, cwd = context
    assert child["PATH"] == "" and not any(k.startswith("RYUPY_") for k in child)
    base = read(out / "receipt.json")
    assert base["cli"] == sha(CLI) and len(base["source"]) == 14
    assert all(sha(out / name) == MARKDOWN for name in ("cp-3.9.25.html", "cp-3.12.13.html", "off.html"))
    return context, freeze(exe.parent), base["runs"]["off"]["mapped"]


def qualify(arm, work, out, profiles, batch, md):
    dist, original, images = batch
    expected = original if arm == "A" else exchange(dist, original, profiles["out"])
    rec = batch_check(arm, work, out)
    assert freeze(dist) == expected and rec["mapped"] == {**images, DLL: sha(profiles["out"])}
    (m, exe, app, dll, child, cwd), initial, mapped = md
    if arm == "A":
        assert freeze(exe.parent) == initial and mapped[DLL][2] == sha(profiles["codec"])
        return
    expected = exchange(exe.parent, initial, profiles["codec"])
    status, html = m.loader_witness(exe, app, dll, child, cwd)
    assert status == (0, b"", b"") and freeze(exe.parent) == expected
    assert html == (out / "markdown/off.html").read_bytes()
    wanted = json.loads(json.dumps(mapped))
    wanted[DLL][2] = sha(profiles["codec"])
    assert json.loads(json.dumps(m.last_maps["mapped"])) == wanted
    (out / "markdown" / (arm + ".html")).write_bytes(html)
    save(out / "markdown" / (arm + ".json"), dict(**m.last_maps, html=m.sha(html)))


def main(work, out):
    assert sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython"
    assert not any(k.startswith("RYUPY_") for k in os.environ)
    assert run.revision("HEAD") == os.environ["GITHUB_SHA"] and overlay.REPO == run.REPO
    inputs = {
        "crates": "bfcefc207c6c5e0e79015c8d9dba748465ca0311",
        "runtime/RyuPy.Runtime": "e331be5bca1dcae4f4f398c3553a6396f4494c31",
        "runtime/Directory.Build.props": "7f69857f57110be333798af952d712022bee9440",
        "tools/batch_body": "c59baa63cc96beed8c63565e86bf97621c72eeb6",
        "tools/batch_sites": "27c7521047ce10e4b620bbced686a63559e73b01",
        "tools/recipe_alloc": "1159d9f22f61e9e73b4caf642954d5e6b6ba1f9a",
    }
    assert all(run.revision("HEAD:" + k) == v for k, v in inputs.items())
    save(out / "inputs.json", dict(head=run.revision("HEAD"), tree=run.revision("HEAD^{tree}"),
                                   parent=run.revision("HEAD^"), inputs=inputs, changed=overlay.TARGET,
                                   crates=run.revision("HEAD:crates"), cli=sha(CLI), timing=None,
                                   dynamic_execution="unverified", source_free=False, promotion=False))
    seen = set()
    for arm in "AMB":
        profiles = build(arm, work, out)
        hashes = {k: sha(d) for k, d in profiles.items()}
        assert len(set(hashes.values())) == 2 and not seen.intersection(hashes.values())
        seen.update(hashes.values())
        reader = controls(arm, work, out, profiles)
        if arm == "A":
            batch = stock_batch(work, out)
            md = stock_markdown(work, out / "markdown")
        else:
            assert reader == read(out / "A.json")["reader"]
        qualify(arm, work, out, profiles, batch, md)
        assert hashes == {k: sha(d) for k, d in profiles.items()}
        save(out / (arm + ".json"), dict(arm=arm, runtimes=hashes, reader=reader, passed=True))
        print(arm, "JIT 语义通过", hashes, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("必须启用断言")
    main(*(Path(v).resolve(strict=True) for v in sys.argv[1:]))
