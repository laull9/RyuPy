"""单一已验收入口，不将外壳等同于内部 NativeAOT，也不推断目录版或默认能力。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

# 共享锁定源码中的清单、ILC 输入、独占构建、全清理搬迁和加载器合同。
TESTS = Path.cwd() / "tests"
sys.path[:0] = [str(TESTS / "aot/owned_type"), str(TESTS)]
from publish import (DENY, FORBIDDEN, STATIC, check, digest, read_sdk_version,
                     refs_ok, snapshot, verify_manifest)
import run_projects_onefile as gate

loader = runpy.run_path(str(TESTS / "aot/ordinary_mi/view_gate.py"))["verify_clean_loader"]
BLOB = "93b86af7a9867cc46d817060198c09b4a9f8898b"
OUTPUT = "d10e0be4c47169658a56af6bca1062ce055929ed331c46006d6005971321679f"


def oracle(args, identity):
    source = Path(__file__).with_name("primary.py").read_bytes()
    check(hashlib.sha1(b"blob %d\0" % len(source) + source).hexdigest() == BLOB, "source")
    evidence = args.jit / "primary"
    report = evidence / "identity.json"
    prior = json.loads(report.read_bytes())
    check(prior["source"] == BLOB and prior["expected"] == "CP parity" and
          prior["actual"] == prior["cp"] == OUTPUT, "wrong JIT result")
    for name in ("cli", "runtime"):
        check(prior[name] == identity[name], "wrong " + name)
    for stem in ("cp39", "cp312", "jit"):
        check((evidence / (stem + ".exit")).read_bytes() == b"0" and
              not (evidence / (stem + ".stderr")).read_bytes() and
              digest(evidence / (stem + ".stdout")) == OUTPUT, stem)
    identity.update(jit_pe=prior["pe"], jit_reference=digest(report), source=BLOB)
    return source, (evidence / "cp312.stdout").read_bytes()


def inspect(release, proof, identity):
    log = (proof / "build.stderr").read_text()
    attempt, = (release / "primary.build").glob("attempt-*")
    pe, runtime = attempt / "primary.dll", attempt / "RyuPy.Runtime.dll"
    emitted = [Path(line.split("：", 1)[1]) for line in log.splitlines()
               if line.startswith("CIL 中间产物：")]
    check(emitted == [pe] and digest(runtime) == identity["runtime"], emitted)
    host, = attempt.glob("ryupy-aot-*/host")
    project = host / "Host.csproj"
    xml = ET.parse(project)
    check(xml.findtext("./PropertyGroup/PublishAot") == "true" and
          (host / "Program.cs").read_text() == STATIC, "not a static NativeAOT host")
    refs_ok([Path(ref.text) for ref in xml.findall("./ItemGroup/Reference/HintPath")], (pe, runtime))
    sdk = read_sdk_version(host / "sdk.version")
    check(sdk == "10.0.404", sdk)
    rsp, = host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    lines = rsp.read_text(encoding="utf-8-sig").splitlines()
    check(not any(tag in rsp.read_bytes().lower() for tag in DENY), "provider in ILC")
    refs_ok([Path(line[3:].strip('"')) for line in lines if line.startswith("-r:")], (pe, runtime))
    name = xml.findtext("./PropertyGroup/AssemblyName")
    main, = [host / line.strip('"') for line in lines if not line.startswith("-")
             and line.strip('"').endswith(".dll")]
    check(name.startswith("RyuPyAotHost_") and main.name == name + ".dll" and
          main.resolve().is_relative_to(host.resolve()), main)
    dist = release / "primary.dist"
    manifest = verify_manifest(dist, dist / "primary", "linux-x64", sdk, expected_instance_modules=())
    check([(s["module_name"], s["logical_source"]) for s in manifest["sources"]] ==
          [("__main__", "entry/primary.py")], manifest["sources"])
    for role, path in (("compiled_managed_input", pe), ("runtime_managed_input", runtime)):
        item, = [x for x in manifest["build_inputs"] if x["role"] == role]
        check(item["size"] == path.stat().st_size and item["sha256"] in ("", digest(path)), item)
    files, _ = snapshot(dist)
    check(not any(Path(f).suffix.lower() in {".py", ".pyc", ".pyo", ".dll", ".pyz", ".zip"}
                  or any(tag in os.fsencode(f).lower() for tag in FORBIDDEN) for f in files), files)
    check(files["primary"] != identity["shell"], "inner/shell identity")
    for path in (project, rsp, dist / "ryupy-artifact.json", host / "Program.cs", host / "sdk.version"):
        shutil.copy2(path, proof)
    identity.update(pe=digest(pe), host=digest(main), rsp=digest(rsp), project=digest(project), dist=files)


def qualify(args, identity):
    source, expected = oracle(args, identity)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "DOTNET_ROOT", "NUGET_PACKAGES")
           if k in os.environ}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "inputs"
        proof = Path(work) / "proof"
        root.mkdir()
        proof.mkdir()
        entry = root / "primary.py"
        entry.write_bytes(source)
        try:
            row, binary = gate.build(args.cli, entry, [], root / "build", proof, env)
            check(binary is not None and entry.read_bytes() == source, row)
            identity["shell"] = digest(binary)
            inspect(root / "build", proof, identity)
            result, streams = gate.relocate(binary, root, proof)
            moved = proof.parent / "搬迁 product" / "primary"
            check(not root.exists() and not result["failure"] and result["exit"] == 0 and
                  streams == (expected, b"") and snapshot(moved.parent)[0] ==
                  {"primary": identity["shell"]}, result)
            identity["clean"] = digest(proof / "native.stdout")
            trace = loader(moved, streams)
            (proof / "loader.log").write_bytes(trace)
            starts = [line for line in trace.splitlines() if b"transferring control:" in line]
            check(len(starts) == 2 and sum(b"ryupy-onefile-" in line for line in starts) == 1 and
                  not any(token in trace.lower() for token in FORBIDDEN), starts)
            identity.update(loader=digest(proof / "loader.log"), result="passed")
        finally:
            shutil.copytree(proof, args.evidence / "proof")


def main():
    parser = argparse.ArgumentParser()
    for label in ("cli", "runtime", "jit", "evidence"):
        parser.add_argument("--" + label, type=lambda x: Path(x).resolve(), required=True)
    args = parser.parse_args()
    check(sys.version_info[:3] == (3, 12, 13) and sys.flags.isolated and sys.flags.no_site
          and sys.dont_write_bytecode, "requires CPython 3.12.13 -IBS")
    check("RYUPY_RUNTIME_DIR" not in os.environ and "NativeTypeOwners" not in os.environ,
          "unexpected Runtime override")
    args.evidence.mkdir()
    identity = dict(cli=digest(args.cli), runtime=digest(args.runtime), scope="primary-onefile-on",
                    promotion=False, result="failed")
    try:
        qualify(args, identity)
    finally:
        print(identity, flush=True)
        (args.evidence / "receipt.json").write_text(json.dumps(identity, indent=2))


if __name__ == "__main__":
    main()
