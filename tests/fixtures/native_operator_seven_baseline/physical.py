import hashlib, json, os, pathlib, runpy, shutil, subprocess, sys
import xml.etree.ElementTree as ET
from types import SimpleNamespace
t, project_root, upstream, out, results = map(pathlib.Path,sys.argv[1:])
root = pathlib.Path.cwd()
cli = pathlib.Path(os.environ["CARGO_TARGET_DIR"]) / "debug/ryupy"
cases = ("numeric","syntax","alias_binding","callbacks","callback_syntax","functional")
records = [json.loads(line) for line in (t / "operator-build.jsonl").read_text().splitlines()]
assert [r["features"] for r in records if r.get("target",{}).get("name") == "ryupy_driver"] == [[]]
embedded, = [pathlib.Path(r["out_dir"]) / "dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
             for r in records if r.get("reason") == "build-script-executed" and "/crates/ryupy-driver#" in r["package_id"]]
h = runpy.run_path(str(root / "tests/validation/linked_property_setter_gate/common.py"))
digest, run, verify_payload = (h[k] for k in ("digest","run","verify_payload"))
sys.path.insert(0,str(root / "tests"))
from benchlib.artifact import verified_native
runtime_sha = digest(embedded)
print("FRESH_CLI_RUNTIME",digest(cli),embedded,runtime_sha,flush=True)
env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
dist,bundle = out/"entry.dist",out/"entry.onefile"
outer = verified_native(out,SimpleNamespace(name="entry"),(results/"onefile-build.err").read_bytes(),mode="onefile")
inner = dist/"entry"
assert list(bundle.iterdir()) == [outer] and outer == bundle/"entry"
for binary in (inner,outer):
    assert binary.is_file() and binary.read_bytes()[:6] == b"\x7fELF\x02\x01"
    subprocess.run(["file",str(binary)],check=True)
    subprocess.run(["readelf","-h",str(binary)],check=True)
assert not any(p.suffix.lower() in (".py",".pyc",".pyo") or "libpython" in p.name.lower()
               or p.name.lower() in ("cpython-provider.json","ryupy-cpython.json") for p in dist.rglob("*"))
manifest = json.loads((dist/"ryupy-artifact.json").read_bytes())
expected = {"__main__":upstream/"entry.py"}
rows = manifest["sources"]
assert len(rows) == len(expected) == 1 and {r["module_name"] for r in rows} == set(expected)
assert {r["module_id"]:r["module_name"] for r in rows} == {r["id"]:r["name"] for r in manifest["modules"]}
assert [r["module_name"] for r in rows if r["module_id"] == manifest["entry"]["module_id"]] == ["__main__"]
for row in rows:
    name = row["module_name"]
    actual_sha = digest(expected[name])
    declared = row["compiled_text_sha256"]
    assert declared in ("",actual_sha),(name,declared,actual_sha)
    print("ACTUAL_OPERATOR_STATIC_SOURCE",name,row["logical_source"],actual_sha,
          "compiler_digest_available",bool(declared),flush=True)
attempt, = (out/"entry.build").glob("attempt-*")
attempt = attempt.resolve(strict=True)
project_file, = attempt.rglob("Host.csproj")
host = project_file.parent
xml = ET.parse(project_file)
name = xml.findtext("./PropertyGroup/AssemblyName") or ""
assert name.startswith("RyuPyAotHost_") and xml.findtext("./PropertyGroup/PublishAot") == "true"
refs = xml.findall("./ItemGroup/Reference/HintPath")
targets = {pathlib.Path(n.text).name:pathlib.Path(n.text).resolve(strict=True) for n in refs}
assert len(refs) == 2 and set(targets) == {"entry.dll","RyuPy.Runtime.dll"}
assert all(p.is_relative_to(attempt) for p in targets.values())
pe = targets["entry.dll"]
assert pe.read_bytes()[:2] == b"MZ" and digest(targets["RyuPy.Runtime.dll"]) == runtime_sha
subprocess.run(["file",str(pe)],check=True)
decoder = root/"tests/validation/source_provenance/ci/read_pe_decoder.py"
parsed = run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],root,env,timeout=180)
assert parsed.returncode == 0 and not parsed.stderr,(parsed.returncode,parsed.stderr)
decoded = json.loads(parsed.stdout)
assert decoded["sha256"] == digest(pe)
calls = [i["target"] for m in decoded["methods"] for i in (m.get("body") or {}).get("instructions",[]) if "target" in i]
native_calls = [c for c in calls if c["owner"] == "RyuPy.Runtime.PyModules" and c["name"].startswith("Register")]
assert native_calls
print("ACTUAL_ENTRY_CIL",digest(pe),len(decoded["methods"]),native_calls,flush=True)
rsp, = attempt.rglob("*.ilc.rsp")
inputs = {}
for line in rsp.read_text(encoding="utf-8-sig").splitlines():
    arg = line.strip()
    ref = arg.startswith("-r:")
    candidate = pathlib.Path(arg.removeprefix("-r:").strip('"'))
    key = candidate.name
    assert key.lower() != "ryupy.cpython.dll" and "libpython" not in key.lower()
    if key not in targets and key != name+".dll":
        continue
    assert key not in inputs and ref == (key in targets)
    p = (host/candidate).resolve(strict=True)
    assert p.is_relative_to(attempt)
    if key in targets:
        assert digest(p) == digest(targets[key])
    inputs[key] = {"path":str(p.relative_to(attempt)),"sha256":digest(p)}
assert inputs.keys() == {*targets,name+".dll"}
assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip() == "10.0.404"
assert digest(host.parent/"publish"/name) == digest(inner)
proof = {"project_sha256":digest(project_file),"pe_sha256":digest(pe),"response_sha256":digest(rsp),
         "runtime_sha256":runtime_sha,"elf_sha256":digest(inner),"inputs":inputs,"sdk":"10.0.404"}
print("ACTUAL_PE_ILC_ELF",json.dumps(proof,sort_keys=True),flush=True)
payload = verify_payload(dist,outer,project_root/"payload-replay",env)
print("ACTUAL_ONEFILE_PAYLOAD",json.dumps(payload,sort_keys=True),flush=True)
moved = t/"OPERATOR moved 中文"
moved.mkdir()
binary = moved/"entry"
shutil.copy2(outer,binary)
assert digest(binary) == payload["launcher_sha256"] and list(moved.iterdir()) == [binary]
shutil.rmtree(project_root)
assert not project_root.exists() and not upstream.exists() and not out.exists()
def triple(p):
    return p.returncode,p.stdout,p.stderr
for case in cases:
    scratch = t/(case+"-clean")
    scratch.mkdir()
    cwd,home,tmp = (scratch/n for n in ("cwd","home","tmp"))
    for d in (cwd,home,tmp):
        d.mkdir()
    clean = dict(PATH="",HOME=str(home),TMPDIR=str(tmp),XDG_CACHE_HOME=str(home/".cache"),
                 PYTHONHOME="/absent",PYTHONPATH="/absent",DOTNET_ROOT="/absent",LANG="C.UTF-8",
                 LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    expected = (int((results/(case+"-jit0.rc")).read_text()),
                (results/(case+"-jit0.out")).read_bytes(),(results/(case+"-jit0.err")).read_bytes())
    actual = run([binary,case],cwd,clean,timeout=300)
    for ext,data in (("out",actual.stdout),("err",actual.stderr),("rc",str(actual.returncode).encode()+b"\n")):
        (results/(case+"-onefile."+ext)).write_bytes(data)
    print("RAW_MOVED_OPERATOR",case,actual.returncode,repr(actual.stdout),repr(actual.stderr),flush=True)
    assert expected[0] == 0 and expected[2] == b"" and triple(actual) == expected
    trace = scratch/"ld"
    trace.mkdir()
    audited = run([binary,case],cwd,dict(clean,LD_DEBUG="files",LD_DEBUG_OUTPUT=str(trace/"open")),timeout=300)
    assert triple(audited) == expected
    logs = sorted(trace.glob("open.*"))
    raw = b"".join(p.read_bytes() for p in logs)
    assert raw.count(b"transferring control:") == 2
    assert all(token not in raw.lower() for token in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr",b"libhostpolicy",b"libryupy_cpython"))
    assert not list(tmp.iterdir()) and list(moved.iterdir()) == [binary] and digest(binary) == payload["launcher_sha256"]
    print("MOVED_OPERATOR_RAW_EXACT",case,"loader",len(logs),hashlib.sha256(raw).hexdigest(),
          "source_deleted",not project_root.exists(),"binary",digest(binary),flush=True)
print("OPERATOR_PHYSICAL_COMPLETE six source-deleted moved remaining-seven operator groups raw exact JIT0; strict CP312 partition checked independently; scoped only, no full-project or formal claim.",flush=True)
