"""实验 CLI 验收。独立临时目录，同版 CPython 与未改应用字节对照，无开发版宿主。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from gate import check, digest, extract

OPTION = "--experimental-native-text-abi"
SAMPLE = "click_sample"
ALLOWED = {"encodings/__init__.py", "encodings/aliases.py", "encodings/utf_8.py"}


def command(cli, src, entry, out, extra):
    p = subprocess.run([cli, entry + ".py", "--native", "--mode", "jit", "-o", out, *extra],
                       cwd=src, capture_output=True)
    (out.parent / (out.name + ".build.log")).write_bytes(p.stdout + p.stderr)
    return p


def inspect(root, source, proof, *, attempt=None, flat=False):
    folder = root if flat else root / "internal"
    emission = folder if attempt is None else attempt
    cfg = folder / "ryupy-cpython.json"
    report = json.loads((folder / "cpython-provider.json").read_bytes())
    policy = json.loads(cfg.read_bytes())
    check(policy["schema"] == 3 and "cil_import_policy" not in policy and not policy["modules"], policy)
    check(policy["native_interface_policy"] == dict(schema=1, layout="_io.TextIOWrapper",
          lookup="_codecs.lookup", encoding="utf-8"), "symbol contract")
    check(report["execution"] == "ryupy_compiled_entry" and report["stdlib_provider"] == "csharp_runtime"
          and report["entry_provider"] == "ryupy_compiled_source"
          and report["entry_script"] is None and not any(report[k] for k in
          ("modules", "package_inventory", "declared_modules", "payloads", "dynamic_modules", "delegated_local_modules")),
          "unexpected package/stdlib delegation")
    active = json.loads((emission / (SAMPLE + ".source-plan.json")).read_bytes())["modules"]
    compiled = {key: digest(Path(m["source"])) for key, m in active.items() if m["provider"] == "user_source"}
    check(compiled == source and len(compiled) == 16, "changed compiled owners")
    for name in ("io", "codecs", "typing", "sys"):
        check(active[name]["provider"] == "csharp_runtime", name)
    base = folder / "python/lib/python3.12"
    check({str(p.relative_to(base)) for p in root.rglob("*.py")} == ALLOWED, "unexpected Python file")
    check(not list(root.rglob("*.pyc")), "unexpected bytecode")
    for p in (cfg, folder / "cpython-provider.json", emission / (SAMPLE + ".source-plan.json")):
        shutil.copy(p, proof)
    print("JIT" if attempt is None else "AOT", digest(emission / (SAMPLE + ".dll")),
          len(compiled), sorted(ALLOWED), flush=True)
    return cfg


def execute(folder, proof, label, expected=None, refusal=None, *, scratch=None, shell=False):
    r = proof / (label + ".json")
    env = dict(PATH="/nonexistent", PYTHONHOME="/missing", PYTHONPATH="/missing", LC_ALL="C.UTF-8",
               DOTNET_ROOT=os.environ["DOTNET_ROOT"], RYUPY_CPYTHON_EXECUTION_AUDIT="1",
               RYUPY_CPYTHON_REPORT=str(r))
    if scratch is not None:
        env.update(TMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch), DOTNET_ROOT="/missing")
    p = subprocess.run([folder / SAMPLE], cwd=folder.parent, env=env, capture_output=True)
    (proof / (label + ".out")).write_bytes(p.stdout)
    (proof / (label + ".err")).write_bytes(p.stderr)
    print(label, p.returncode, len(p.stdout), p.stderr[:220], flush=True)
    if refusal is not None:
        check(p.returncode == 1 and not p.stdout and refusal in p.stderr, (label, p.stderr[:1200]))
        check(not r.exists(), "unexpected host in refusal")
        return
    check(p.returncode == 0 and not p.stderr and p.stdout == expected, p.stderr[:1600])
    d = json.loads(r.read_bytes())
    check(d["state"] == "closed" and not d["synchronization_failure"] and not any(d[k] for k in
          ("pending_releases", "late_releases", "managed_roots", "handles", "active_leases")), "not closed")
    a = d["execution_audit"]
    check(a["hook_installed"] and a["finalized"] and a["startup_frames"] and not any(a[k] for k in (
          "complete", "startup_complete", "dropped_frames", "coverage_failures", "runtime_frames", "shutdown_frames")),
          ("unexpected CPython activity", a["runtime_frames"]))
    check(d["native_interface_policy"] == dict(schema=1, module_provider=False, published=True,
          utf8_acquisitions=1, cold_rejections=0, runtime_complete=False), d["native_interface_policy"])
    check(set(d["module_paths"]) == {"encodings", "encodings.aliases", "encodings.utf_8"}, d["module_paths"])
    payload = Path(d["shim_library"]).parent
    if shell:
        check(payload.parent == scratch and payload.name.startswith("ryupy-onefile-")
              and not list(scratch.iterdir()), "extraction root or cleanup")
    else:
        check(payload == folder / "internal", "unexpected inner root")
    check(all(Path(p).is_relative_to(payload / "python") for p in d["module_paths"].values()), "origin")
    check(d["python_library"] == str(payload / "python/lib/libpython3.12.so.1.0")
          and d["shim_library"] == str(payload / "libryupy_cpython.so"), "library")
    check(not any(d["call_carriers"][k] for k in ("native_calls", "native_live", "code_origin_active", "managed_handles")),
          "unexpected Python carriers")
    print("observed", a["startup_frames"], a["runtime_frames"], d["bridge_calls"], flush=True)


def test(cli, archive, work):
    work.mkdir()
    proof = work / "proof"
    proof.mkdir()
    src = work / "input"
    extract(archive, src)
    oracle = subprocess.run([sys.executable, "-EBS", SAMPLE + ".py"], cwd=src, capture_output=True, check=True)
    check(len(oracle.stdout) == 30 and not oracle.stderr, oracle.stderr)
    (proof / "oracle.out").write_bytes(oracle.stdout)
    off = work / "off"
    p = command(cli, src, SAMPLE, off, [])
    check(not p.returncode, p.stderr[:800])
    execute(off, proof, "off", refusal=b"runtime bases currently require an ordinary user class")
    m = json.loads((off / "internal" / (SAMPLE + ".source-plan.json")).read_bytes())["modules"]
    source = {key: digest(Path(o["source"])) for key, o in m.items() if o["provider"] == "user_source"}
    for i, arg in enumerate(["--omit-compiled-sources", "--require-cil-import-plan", "--experimental-stock-module-namespaces"]):
        dest = work / ("mixed" + str(i))
        p = command(cli, src, SAMPLE, dest, [OPTION, arg])
        check(p.returncode and arg.encode() in p.stderr and not dest.exists(), p.stderr[:400])
    target = work / "candidate"
    p = command(cli, src, SAMPLE, target, [OPTION])
    check(not p.returncode, p.stderr[:1600])
    final = work / "移 动" / "app"
    final.parent.mkdir()
    target.rename(final)
    cfg = inspect(final, source, proof)
    shutil.rmtree(src)
    execute(final, proof, "on", expected=oracle.stdout)
    raw = cfg.read_bytes()
    try:
        for key, patch in (("stock", {"schema": 2}), ("old", {"schema": 1}), ("module", {"modules": ["time"]}),
                           ("cwd", {"search_paths": ["."]}), ("alternate", {"native_interface_policy": dict(
                            json.loads(raw)["native_interface_policy"], encoding="cp1252")})):
            cfg.write_text(json.dumps({**json.loads(raw), **patch}))
            execute(final, proof, key, refusal=b"native_interface_policy")
    finally:
        cfg.write_bytes(raw)
    execute(final, proof, "restored", expected=oracle.stdout)


if __name__ == "__main__":
    test(*(Path(x).resolve() for x in sys.argv[1:]))
