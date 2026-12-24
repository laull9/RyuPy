"""Current strict-native qualification of the unchanged tracked FastAPI app.
No business provider, external services, source rewriting, or implicit feature use.
"""
import hashlib,json,os,re,runpy,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path.cwd();proof=Path(os.environ["PROOF"]);proof.mkdir(exist_ok=True)
cli=Path(os.environ["CLI"]).resolve(strict=True);cp=Path(os.environ["CP"]).absolute()
site=Path(os.environ["SITE"]).resolve(strict=True);expected_runtime=os.environ["RUNTIME_SHA"]
fixtures=ROOT/"tests/fixtures/projects/fastapi-restful"
assert sys.version_info[:3]==(3,13,3)
assert subprocess.check_output([cp,"-IBS","-c","import sys;print(sys.version.split()[0])"]).strip()==b"3.13.3"
# No CPython provider environment, external connection strings, or inherited user settings.
allowed=("PATH","HOME","TMPDIR","DOTNET_ROOT","RestoreSources","NuGetAudit","CppCompilerAndLinker","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation")
env={k:os.environ[k] for k in allowed if k in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0",PYTHONUTF8="1")
env["HOME"]=str(proof/"home");Path(env["HOME"]).mkdir()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(cmd,cwd,e=env,timeout=900):
    return subprocess.run(list(map(str,cmd)),cwd=cwd,env=e,capture_output=True,timeout=timeout)
def receipt(label,p):
    (proof/(label+".stdout")).write_bytes(p.stdout);(proof/(label+".stderr")).write_bytes(p.stderr)
    print("FASTAPI_STRICT_ACTUAL",label,p.returncode,repr(p.stdout),repr(p.stderr),flush=True)
    return (p.returncode,p.stdout,p.stderr)
def matches(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def inventory(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob("*.py") if p.is_file()}
def copy_original(dest):
    shutil.copytree(fixtures,dest,ignore=shutil.ignore_patterns(".venv",".git","__pycache__","*.pyc","*.db","*.db-wal","*.db-shm"))
    assert inventory(dest)==locked
def compile_original(src,entry,output,label):
    args=[cli,"--native","build",entry,"--aot","-I",site,"-o",output]
    print("FASTAPI_STRICT_COMMAND",label,list(map(str,args)),flush=True)
    r=run(args,src);receipt(label,r)
    if r.returncode:
        errors=re.findall(rb"(?m)^\[E\d{4}\] Error:[^\r\n]+",r.stderr)
        paths=list(output.rglob(entry.stem+".dll"));ilc=list(output.rglob("*.ilc.rsp"));native=list(output.rglob(entry.stem+".dist/"+entry.stem))
        print("FASTAPI_STRICT_NONPASS",label,"FIRST",errors[0].decode("utf8","replace") if errors else None,
              "ALL",[e.decode("utf8","replace") for e in errors],
              "PE",list(map(str,paths)),"ILC",list(map(str,ilc)),"NATIVE",list(map(str,native)),flush=True)
        if r.returncode==1 and errors and not paths and not ilc and not native:
            return None
        raise AssertionError((label,"not established as front-end failure",r.returncode))
    return r

def provenance(output,stem,label):
    sys.path.insert(0,str(ROOT/"tests"));sys.path.insert(0,str(ROOT/"tests/aot"))
    from manifest_verify import image_header,no_duplicate_keys
    from manifest_files import check_artifacts
    from application_layout import application_layout
    import xml.etree.ElementTree as ET
    d=output/(stem+".dist");lay=application_layout(d,require_canonical=True);lay.check_public_root(d/stem)
    image_header(d/stem,"linux-x64")
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert m["kind"]=="ryupy-native-aot-artifact" and m["target"]["rid"]=="linux-x64"
    inv=check_artifacts(d,m["artifacts"],lay.relative_manifest,allow_omitted=True)
    actual={p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()};assert actual==set(inv)
    assert not any("libpython" in n.lower() or Path(n).name=="cpython-provider.json" or Path(n).suffix in (".py",".pyc",".dll") for n in actual)
    attempt,=(output/(stem+".build")).glob("attempt-*")
    project,=attempt.rglob("Host.csproj");host=project.parent;xml=ET.parse(project)
    name=xml.findtext("./PropertyGroup/AssemblyName");assert name.startswith("RyuPyAotHost_") and xml.findtext("./PropertyGroup/PublishAot")=="true"
    refs=xml.findall("./ItemGroup/Reference/HintPath");targets={Path(n.text).name:Path(n.text).resolve(strict=True) for n in refs}
    assert len(refs)==2 and set(targets)=={stem+".dll","RyuPy.Runtime.dll"} and sha(targets["RyuPy.Runtime.dll"])==expected_runtime
    rsp,=attempt.rglob("*.ilc.rsp");inputs={}
    for raw in rsp.read_text(encoding="utf-8-sig").splitlines():
        raw=raw.strip();ref=raw.startswith("-r:");p=Path(raw.removeprefix("-r:").strip('"'));key=p.name
        assert "libpython" not in key.lower() and key.lower()!="ryupy.cpython.dll"
        if key not in targets and key!=name+".dll":continue
        actual=(host/p).resolve(strict=True);assert actual.is_relative_to(attempt)
        assert ref==(key in targets) and key not in inputs
        if key in targets:assert sha(actual)==sha(targets[key])
        inputs[key]=sha(actual)
    assert set(inputs)=={*targets,name+".dll"}
    assert sha(d/stem)==sha(host.parent/"publish"/name)
    pe=targets[stem+".dll"];decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    decoded=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],cwd=ROOT,capture_output=True,timeout=180)
    assert decoded.returncode==0,decoded.stderr[-4000:];p=json.loads(decoded.stdout);assert p["sha256"]==sha(pe)
    registration=[];cold=[]
    for fn in p["methods"]:
        ins=(fn.get("body") or {}).get("instructions",[])
        for i,x in enumerate(ins):
            t=x.get("target",{})
            assert "CPython" not in t.get("owner","") and t.get("name") not in ("RunEntry","RegisterStockModuleSourceLocated","RegisterStockEntrySourceLocated")
            if t.get("owner")=="RyuPy.Runtime.PyModules" and t.get("name","").startswith("Register"):
                args=[q.get("string") for q in ins[max(0,i-24):i] if q.get("string") is not None]
                registration.append((fn["method"]["name"],t["name"],args))
    mods={r["name"] for r in m["modules"]}
    assert {"__main__","routes.player_route","routes.health_route","databases.player_database","models.player_model","services.player_service"}<=mods,mods
    assert registration
    print("FASTAPI_STRICT_ACTUAL_ILC_PE",label,{"inputs":inputs,"rsp":sha(rsp),"elf":sha(d/stem),"module_names":sorted(mods),"registrations":registration},flush=True)
    (proof/(label+"-manifest.json")).write_text(json.dumps(m,ensure_ascii=False,indent=2))
    (proof/(label+"-actual-analysis.json")).write_text(json.dumps({"inputs":inputs,"rsp":sha(rsp),"registrations":registration,"pe_sha":sha(pe)},ensure_ascii=False))
    return d

def moved_plain(exe,cwd,label):
    cwd.mkdir();tmp=cwd/"tmp";tmp.mkdir()
    e=dict(PATH="",HOME=str(cwd),TMPDIR=str(tmp),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",
           LC_ALL="C.UTF-8",DATABASE_URL="sqlite+aiosqlite:///"+str(cwd/"private.sqlite"),LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(cwd/"ld"))
    p=run([exe],cwd,e,timeout=60);receipt(label,p)
    logs=sorted(cwd.glob("ld.*"));assert len(logs)==1
    audit=b"".join(x.read_bytes() for x in logs);assert b"transferring control:" in audit and not re.search(rb"libpython|RyuPy[.]CPython|libcoreclr|libhostfxr",audit,re.I)
    print("FASTAPI_STRICT_LOADER",label,len(logs),hashlib.sha256(audit).hexdigest(),flush=True)
    return p

def probe_after_qualified(work):
    # Reuse the exact original thin server entry, and original exercise()/live() lifecycle
    # as-is (oracle-mode wrapper suppresses the provider-specific report only).
    original=ROOT/"tests/general_projects/fastapi_tcp/server_probe.py"
    cpdir=work/"cp-probe";src=work/"strict-probe";copy_original(cpdir);copy_original(src)
    for d in (cpdir,src):shutil.copyfile(original,d/"probe.py")
    out=work/"probe-out";r=compile_original(src,src/"probe.py",out,"strict-probe-build")
    if r is None:
        print("FASTAPI_STRICT_RESULT PROBE_COMPILER_BOUNDARY_NOT_TCP_PASS",flush=True);return
    dist=provenance(out,"probe","probe")
    # Actual oracle on the exact original service; no private/external database.
    h=runpy.run_path(str(ROOT/"tests/general_projects/fastapi_tcp/check.py"));fn=h["exercise"]
    cpwork=work/"cp-exercise";cpwork.mkdir();expected=fn([cp,"-B",cpdir/"probe.py"],"oracle",cpwork,env)
    delivered=work/"搬迁 backend";shutil.move(dist,delivered)
    shutil.rmtree(src);shutil.rmtree(out);shutil.rmtree(cpdir)
    # Remove private site and interpreter only after all compiler and CP work. The
    # running driver itself is a process that loaded Python, never an execution dependency of the ELF.
    venv=site.parents[2];assert (venv/"pyvenv.cfg").is_file()
    shutil.rmtree(venv);assert not site.exists()
    nativework=work/"native-exercise";nativework.mkdir()
    empty=work/"empty";empty.mkdir()
    clean=dict(PATH="",HOME=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",
               LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(nativework/"ld"))
    # The native executable is called directly; do not request/expect a CPython host report.
    native=fn([delivered/"probe"],"oracle",nativework,clean)
    assert native==expected
    traces=sorted(nativework.glob("ld.*"));assert len(traces)==2
    data=b"".join(p.read_bytes() for p in traces);assert data.count(b"transferring control:")==2 and not re.search(rb"libpython|RyuPy[.]CPython|libcoreclr|libhostfxr",data,re.I)
    (proof/"http-oracle.json").write_text(expected);(proof/"http-native.json").write_text(native)
    print("FASTAPI_STRICT_RESULT ACTUAL_TCP_PURE_NATIVE",len(json.loads(native)),hashlib.sha256(data).hexdigest(),flush=True)

locked=inventory(fixtures);assert len(locked)>5 and "main.py" in locked
(proof/"locked-python-files.json").write_text(json.dumps(locked,sort_keys=True,indent=2))
print("FASTAPI_STRICT_LOCKED_SOURCE",len(locked),sha(fixtures/"main.py"),flush=True)
with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as td:
    work=Path(td);src=work/"strict";copy_original(src);cpdir=work/"cp";copy_original(cpdir)
    # No network server is started here. Original main only initializes app and routers.
    cp_env=dict(env,DATABASE_URL="sqlite+aiosqlite:///"+str(cpdir/"private.sqlite"))
    oracle=run([cp,"-B",cpdir/"main.py"],cpdir,cp_env,timeout=90);receipt("cp-main",oracle);assert oracle.returncode==0
    out=work/"main-out";result=compile_original(src,src/"main.py",out,"strict-main-build")
    assert all((src/n).is_file() and sha(src/n)==d for n,d in locked.items())
    if result is None:print("FASTAPI_STRICT_RESULT ORIGINAL_MAIN_COMPILER_BOUNDARY_NOT_NATIVE",flush=True)
    else:
        d=provenance(out,"main","main");dest=work/"搬迁 main";shutil.move(d,dest);shutil.rmtree(src);shutil.rmtree(out)
        actual=moved_plain(dest/"main",work/"main-exec","strict-main-moved")
        if matches(actual,oracle):probe_after_qualified(work)
        else:print("FASTAPI_STRICT_RESULT ORIGINAL_MAIN_RUNTIME_DIFFERENCE_NOT_NATIVE",flush=True)
    assert inventory(fixtures)==locked
