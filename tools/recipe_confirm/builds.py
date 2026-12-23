"""仅消费 12a17f89 语义门的实际产物；JIT 同 PE，AOT 各自新发布并现场验证 ILC。"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from urllib.parse import unquote

BASE = Path.cwd().resolve()
sys.path[:0] = [str(BASE / d) for d in ("tools/recipe_semantics", "tools/coordinates_blocks",
                                       "tests/validation/native_codec_file", "tests")]
import gate as s3
import probe as md
import blocks
import run_str_encode_aot as aot
from manifest_files import check_artifacts
from manifest_verify import image_header, no_duplicate_keys
from instance_class.contract import pe_timestamp_equivalence
from run_projects_gate import write_json
from run_projects_onefile import run_process, sha256, streams

REV = "12a17f894d5b582d1f89dcb16bc2b49a3b005da7"
TEMP = Path(os.environ["RUNNER_TEMP"]).resolve()
WORK, OUT = TEMP / "body-work", TEMP / "results"
SEM = OUT / "semantic"
MODES = ("jit", "standalone", "onefile")


def publish(entry, paths, arm, mode, runtime, sources, moved, proof):
    """不把单文件的私有 dist 当作独立目录。CLI 的 --diagnostic-stages 仅生成构建期模块报告。"""
    proof.mkdir()
    with tempfile.TemporaryDirectory(dir=WORK) as root:
        dest = Path(root) / "product"
        flag = "--aot" if mode == "standalone" else "--onefile"
        cmd = [s3.CLI, "--native", "build", entry, *paths, "--diagnostic-stages", flag, "-o", dest]
        env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT", "MSBUILDDISABLENODEREUSE",
                                          "DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER", "UseSharedCompilation")}
        env.update(TMPDIR=root, LC_ALL="C.UTF-8", NO_COLOR="1", RYUPY_RUNTIME_DIR=str(runtime.parent))
        run_process(cmd, WORK, env, proof / "build", 720, proof)
        log = streams(proof, "build")[1].decode()
        name = entry.stem
        attempt, = (dest / (name + ".build")).glob("attempt-*")
        host, = attempt.glob("ryupy-aot-*/host")
        pe, rt = attempt / (name + ".dll"), attempt / s3.DLL
        project, program = host / "Host.csproj", host / "Program.cs"
        rsp, = host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
        dist = dest / (name + ".dist")
        package = dist if mode == "standalone" else dest / (name + ".onefile")
        exe = package / name
        for marker, wanted in (("CIL 中间产物：", pe), ("已生成 ", exe)):
            assert [line for line in log.splitlines() if line.startswith(marker)] == [marker + str(wanted)]
        layout = aot.application_layout(dist)
        assert layout.canonical == (mode == "standalone")
        if layout.canonical:
            layout.check_public_root(exe)
        else:
            assert list(package.iterdir()) == [exe]
        data = json.loads(layout.manifest.read_bytes(), object_pairs_hook=no_duplicate_keys)
        assert data["kind"] == "ryupy-native-aot-artifact" and data["schema_version"] in (1, 2, 4)
        assert data["target"]["rid"] == "linux-x64" and data["toolchain"]["sdk_version"] == "10.0.404"
        assert aot.read_sdk_version(host / "sdk.version") == "10.0.404"
        layout.check_artifact_paths(data["artifacts"])
        check_artifacts(dist, data["artifacts"], layout.relative_manifest, allow_omitted=True)
        assert [r["relative_path"] for r in data["artifacts"] if r["role"] == "native_executable"] == [name]
        image_header(dist / name, "linux-x64")
        image_header(exe, "linux-x64")
        assert os.access(exe, os.X_OK)
        plan, decisions = attempt / (name + ".source-plan.json"), attempt / "module-environment.json"
        rows = s3.read(decisions)["modules"]
        records = s3.read(plan)["modules"]
        assert all(r["provider"] in (None, "user_source", "csharp_runtime", "cpython_source") for r in records.values())
        names = {r["module_name"] for r in data["sources"]}
        assert len(data["sources"]) == len(data["modules"]) == len(rows) == len(sources)
        assert set(sources) == names == {r["name"] for r in data["modules"]} == {r["module"] for r in rows}
        assert all(r["compiled"] for r in rows)
        assert {r["module_id"]: r["module_name"] for r in data["sources"]} == {r["id"]: r["name"] for r in data["modules"]}
        assert [r["module_name"] for r in data["sources"] if r["module_id"] == data["entry"]["module_id"]] == ["__main__"]
        assert all(r["compiled_text_sha256"] in ("", sources[r["module_name"]]) for r in data["sources"])
        for key, digest in sources.items():
            row = records[key]
            f = Path(row["source"]).resolve(strict=True)
            assert sha256(f) == digest
            if row["provider"] == "cpython_source":
                assert row["provenance_authorized"] and f.is_relative_to(attempt / "compiler-sources")
            else:
                assert row["provider"] == "user_source" and f.is_relative_to(entry.parent.parent if name == "__main__" else entry.parent)
        if name == "__main__":
            assert data["default_source_plan"]["automatic_instance_modules"] == ["html.parser"]
        xml = ET.parse(project)
        assert xml.findtext(".//PublishAot") == "true" and program.read_text() == aot.STATIC
        lines = rsp.read_text(encoding="utf-8-sig").splitlines()
        main, = [host / s.strip('"') for s in lines if not s.startswith("-") and s.strip('"').endswith(".dll")]
        assert main.name == xml.findtext(".//AssemblyName") + ".dll" and main.resolve(strict=True).is_relative_to(host)
        refs = [Path(s[3:].strip('"')) for s in lines if s.startswith("-r:")]
        assert sha256(rt) == sha256(runtime)
        assert len(data["build_inputs"]) == 2
        for dll, role in ((pe, "compiled_managed_input"), (rt, "runtime_managed_input")):
            hint, = xml.findall(f'.//Reference[@Include="{dll.stem}"]/HintPath')
            assert Path(unquote(hint.text)).samefile(dll) and not dll.is_symlink()
            assert [r for r in refs if r.name == dll.name] == [dll]
            row, = [r for r in data["build_inputs"] if r["role"] == role]
            assert row["size"] == dll.stat().st_size and row["sha256"] in ("", sha256(dll))
        files = aot.snapshot(dist)[0]
        assert not any(Path(f).suffix in {".py", ".pyc", ".dll", ".zip", ".pyz"} for f in files)
        raw = rsp.read_bytes().lower() + os.fsencode("\n".join(files)).lower()
        assert not any(tag in raw for tag in aot.DENY)
        inputs = (main, pe, rt, project, program, rsp, layout.manifest, plan, decisions, host / "sdk.version")
        for f in inputs:
            shutil.copyfile(f, proof / f.name)
            assert sha256(proof / f.name) == sha256(f)
        write_json(proof / "receipt.json", dict(arm=arm, mode=mode, dist=files, exe=sha256(exe),
                   inputs={f.name: sha256(f) for f in inputs}))
        package.rename(moved)
    assert not dest.exists() and sha256(moved / name) == s3.read(proof / "receipt.json")["exe"]
    return files[name]


def prepare(case, dest, proof):
    assert s3.run.revision("HEAD") == REV == s3.read(SEM / "inputs.json")["head"]
    assert s3.run.revision("HEAD^{tree}") == "ddb72f3009c072cca8b33eaa9d4c8302ac427ea4"
    cli = sha256(s3.CLI)
    assert cli == s3.read(SEM / "inputs.json")["cli"]
    batch = case == "batch"
    profile = "out" if batch else "codec"
    if batch:
        src, stock = WORK / "app", WORK / "instrumented"
        entry = src / "batch_report.py"
        paths = (WORK / "paths.txt").read_text().splitlines()
        sources = {k: v[1] for k, v in s3.read(SEM / "batch.json")["sources"].items()}
        expected, doc = (SEM / "cp/stdout").read_bytes(), None
    else:
        src, stock = WORK / "md-src", WORK / "移 位/fixed"
        md.REPO = WORK / "md-input"
        _, doc = md.md_source(src)
        entry, paths = src / "markdown/__main__.py", ["-I", src]
        receipt = s3.read(SEM / "markdown/receipt.json")
        sources = {k: v[1] for k, v in receipt["source"].items()}
        sources.update({k: v["sha256"] for k, v in receipt["catalog"].items()})
        expected = (SEM / "markdown/off.html").read_bytes()
    # 另留 CP 专用目录；编译器读取的原路径必须在实际执行前删除。
    copied = dest / "oracle"
    shutil.copytree(src, copied)
    locations = [str(copied / Path(p).relative_to(src)) for p in paths[1::2]]
    oracle = [Path(sys.executable), "-BS", copied / entry.relative_to(src)], os.pathsep.join(locations)
    name = entry.stem
    products, refs, hashes = {}, {}, {}
    original = s3.freeze(stock)
    for arm in "AMB":
        runtime = WORK / (profile if arm == "A" else profile + "-" + arm) / "bin/RyuPy.Runtime/release" / s3.DLL
        identity = s3.read(SEM / (arm + ".json"))
        assert identity["passed"] and sha256(runtime) == identity["runtimes"][profile]
        for mode in MODES:
            moved = dest / (mode + " 独立 " + arm)
            path = proof / (mode + "-" + arm)
            if mode == "jit":
                shutil.copytree(stock, moved)
                s3.exchange(moved, original, runtime)
                pe = moved / "internal" / (name + ".dll")
                mapped = (s3.read(SEM / arm / "receipt.json")["mapped"] if batch else
                          {k: v[2] for k, v in (receipt["runs"]["off"] if arm == "A" else
                           s3.read(SEM / "markdown" / (arm + ".json")))["mapped"].items()})
                assert mapped[pe.name] == sha256(pe) and mapped[s3.DLL] == sha256(runtime)
                worker = None
            else:
                worker = publish(entry, paths, arm, mode, runtime, sources, moved, path)
                pe = path / (name + ".dll")
            key = mode + "-" + arm
            hashes[key] = pe_timestamp_equivalence(refs.setdefault(mode, pe.read_bytes()), pe.read_bytes())
            products[mode, arm] = (moved / name, worker)
        assert sha256(runtime) == identity["runtimes"][profile]
    assert cli == sha256(s3.CLI) and blocks.files(copied) == blocks.files(src)
    shutil.rmtree(src)
    assert not src.exists()
    write_json(proof / "inputs.json", dict(cli=cli, source_removed=str(src), pe=hashes, sources=sources))
    return products, oracle, doc, expected
