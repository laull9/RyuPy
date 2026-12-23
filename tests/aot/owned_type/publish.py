"""Single static-module qualification. Run only after the matched JIT relocation gate."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback
from types import SimpleNamespace
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from moved import CASES, DENY, audit_pe, check, digest, oracle, snapshot, verify_rows
from application_layout import application_layout
from benchlib.artifact import verified_native
from manifest_verify import read_sdk_version, verify_manifest

STEM = "factory_entry"
STATIC = ("internal static class Program { private static int Main(string[] args) => "
          "global::RyuPy.Generated.Module.Main(args); }\n")
FORBIDDEN = DENY + (b"libryupy_cpython", b"libcoreclr", b"libhostfxr", b"libhostpolicy")


def refs_ok(refs, expected):
    for path in expected:
        check([p for p in refs if p.name == path.name] == [path], ("ILC reference", path))
        check(path.is_file() and not path.is_symlink(), path)
    check(not any(p.name.lower() == "ryupy.cpython.dll" for p in refs), refs)


def inspect(release, log, mode, proof, env, identity):
    shell = mode == "onefile"
    actual = verified_native(release, SimpleNamespace(name=STEM), log, mode=mode)
    dist = release / (STEM + ".dist")
    package = release / (STEM + ".onefile") if shell else dist
    check(actual == package / STEM, actual)
    layout = application_layout(dist, require_canonical=not shell)
    check(layout.canonical != shell, "wrong private or public layout")
    attempt, = (release / (STEM + ".build")).glob("attempt-*")
    pe = attempt / (STEM + ".dll")
    runtime = attempt / "RyuPy.Runtime.dll"
    emitted = [Path(line.split("：", 1)[1]) for line in log.decode().splitlines()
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
    check(not any(tag in rsp.read_bytes().lower() for tag in DENY), "provider in ILC response")
    refs = [Path(line[3:].strip('"')) for line in lines if line.startswith("-r:")]
    refs_ok(refs, (pe, runtime))
    for bad in [refs + [pe], [p for p in refs if p != runtime],
                [proof / pe.name if p == pe else p for p in refs]]:
        try:
            refs_ok(bad, (pe, runtime))
        except RuntimeError:
            continue
        raise AssertionError("ambiguous ILC references")
    name = xml.findtext("./PropertyGroup/AssemblyName")
    check(name.startswith("RyuPyAotHost_"), name)
    main, = [host / line.strip('"') for line in lines if not line.startswith("-")
             and line.strip('"').endswith(".dll")]
    check(main.name == name + ".dll" and main.resolve().is_relative_to(host.resolve()), main)
    data = verify_manifest(dist, dist / STEM, "linux-x64", sdk, expected_instance_modules=())
    check([(s["module_name"], s["logical_source"]) for s in data["sources"]] ==
          [("__main__", "entry/" + STEM + ".py")], data["sources"])
    check([m["name"] for m in data["modules"]] == ["__main__"], data["modules"])
    for role, path in (("compiled_managed_input", pe), ("runtime_managed_input", runtime)):
        row, = [item for item in data["build_inputs"] if item["role"] == role]
        check(row["size"] == path.stat().st_size and row["sha256"] in ("", digest(path)), row)
    files = snapshot(dist)[0]
    check(not any(Path(f).suffix.lower() in {".py", ".pyc", ".pyo", ".dll", ".pyz", ".zip"}
                  or any(tag in os.fsencode(f).lower() for tag in FORBIDDEN) for f in files), files)
    selected = snapshot(package)[0]
    if shell:
        check(set(selected) == {STEM} and list(package.iterdir()) == [actual], selected)
    for path in (project, rsp, layout.manifest, host / "Program.cs"):
        shutil.copy2(path, proof)
    identity.update(inputs=dict(pe=digest(pe), host=digest(main), rsp=digest(rsp), project=digest(project)),
                    dist=files, shipped=selected)
    identity["calls"] = audit_pe(pe, STEM, attempt, env)
    return package


def build_and_move(args, mode, root, proof, identity, source):
    stage = root / "source"
    stage.mkdir()
    entry = stage / (STEM + ".py")
    entry.write_bytes(source)
    release = stage / "release"
    flag = "--onefile" if mode == "onefile" else "--aot"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "DOTNET_ROOT", "NUGET_PACKAGES")
           if k in os.environ}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    for label, cli in (("off", args.disabled), ("on", args.cli)):
        result = subprocess.run([cli, "--native", "build", entry, flag, "-o", release],
                                cwd=stage, env=env, capture_output=True, timeout=720)
        for ext in ("stdout", "stderr"):
            (proof / (label + "." + ext)).write_bytes(getattr(result, ext))
        identity[label + "_exit"] = result.returncode
        check(entry.read_bytes() == source, "source changed")
        if label == "off":
            check(result.returncode == 1 and b"[E0100]" in result.stderr
                  and identity["expected_refusal"] in result.stderr.decode()
                  and not any(release.rglob("*.dll")) and not any(release.glob(STEM + ".*" + "/" + STEM)),
                  result.stderr[-1000:])
            if release.exists():
                shutil.rmtree(release)
        else:
            check(not result.returncode, result.stderr[-2000:])
    package = inspect(release, result.stderr, mode, proof, env, identity)
    target = root / "独立 移位"
    package.rename(target)
    shutil.rmtree(stage)
    check(not stage.exists() and snapshot(target)[0] == identity["shipped"], "move failed")
    return target


def exercise(target, proof, identity, source, expected, case):
    # First run is clean. Separate loader observation covers inner executable and launcher.
    for observe in (False, True):
        label = "loader" if observe else "clean"
        cwd = target.parent / label
        cwd.mkdir()
        events = proof / "entries.jsonl"
        env = dict(HOME=str(cwd), TMPDIR=str(cwd), PATH="", LC_ALL="C.UTF-8")
        if observe:
            env.update(LD_DEBUG="libs,files", LD_DEBUG_OUTPUT=str(proof / "loader"),
                       RYUPY_TEST_CIL_ENTRIES=str(events), RYUPY_PIC="0")
        result = subprocess.run([target / STEM], cwd=cwd, env=env, capture_output=True, timeout=90)
        (proof / (label + ".stdout")).write_bytes(result.stdout)
        (proof / (label + ".stderr")).write_bytes(result.stderr)
        check(not result.returncode and result.stdout == expected and not result.stderr, result)
        check(snapshot(target)[0] == identity["shipped"], "payload mutated")
        identity[label + "_stdout"] = digest(proof / (label + ".stdout"))
    logs = sorted(p for p in proof.glob("loader.*") if p.suffix[1:].isdigit())
    check(len(logs) == (2 if identity["mode"] == "onefile" else 1), logs)
    for log in logs:
        text = log.read_bytes().lower()
        check(b"transferring control:" in text and b"libc.so" in text
              and not any(word in text for word in FORBIDDEN), log)
    identity["loader_logs"] = [digest(p) for p in logs]
    check(events.exists() == identity["probe"], "probe mismatch")
    if identity["probe"]:
        rows = [json.loads(line) for line in events.read_bytes().splitlines()]
        verify_rows(STEM, Path(STEM + ".py"), source, rows, identity)
        check(digest(events) == case["pic0"]["events"], "event drift")
        identity["events"] = digest(events)


def main():
    global STEM
    parser = argparse.ArgumentParser()
    for key in ("cli", "disabled", "runtime", "reference", "moved", "evidence"):
        parser.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--probe", action="store_true", help="use the independently recorded diagnostic build")
    parser.add_argument("--stem", choices=["factory_entry", "factory_cell"], default=STEM)
    args = parser.parse_args()
    STEM = args.stem
    reference = args.reference / "proof.json"
    prior = json.loads(reference.read_bytes())
    check(prior["scope"] == "jit-only" and not prior["failures"] and prior["all_attempted"], reference)
    for stem in CASES:
        rec = json.loads((args.moved / stem / "moved.json").read_bytes())
        check(rec["reference"] == digest(reference) and rec["status"] == "passed", stem)
    check(digest(args.disabled) == prior["disabled"] and digest(args.cli) != prior["disabled"], reference)
    for key in ("cli", "runtime"):
        check((digest(getattr(args, key)) == prior[key]) == args.probe, key)
    case = prior["cases"][STEM]
    source, expected = oracle(STEM, args.reference, case)
    args.evidence.mkdir()
    failed = []
    for mode in ("standalone", "onefile"):
        proof = args.evidence / mode
        proof.mkdir()
        identity = dict(mode=mode, probe=args.probe, promotion=False, cli=digest(args.cli),
                        runtime=digest(args.runtime), reference=digest(reference),
                        source=CASES[STEM][0], expected_refusal=case["off"]["expected_refusal"])
        try:
            with tempfile.TemporaryDirectory() as td:
                target = build_and_move(args, mode, Path(td), proof, identity, source)
                exercise(target, proof, identity, source, expected, case)
            identity["status"] = "passed"
        except Exception as error:
            identity.update(status="failed", error=repr(error))
            failed.append(mode)
            traceback.print_exc()
        print(mode, "probe" if args.probe else "plain", identity["status"], flush=True)
        (proof / "receipt.json").write_text(json.dumps(identity, indent=2), encoding="utf-8")
    check(not failed, failed)


if __name__ == "__main__":
    main()
