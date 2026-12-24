"""Unscored exact-stock vs scratch cold-census. Original fixed business entries unchanged."""
from pathlib import Path as P
import os,sys,subprocess as sp,hashlib,json,shutil,re,platform,statistics,traceback
from urllib.parse import urlparse
root=P(os.environ["GITHUB_WORKSPACE"]);stock=root/"stock";diag=root/"diag";harness=P(__file__).parent
work=P(os.environ["WORKROOT"]);out=work/"receipts";out.mkdir(exist_ok=True)
sys.path.insert(0,str(stock/"tests"));sys.path.insert(0,str(stock/"tests/aot"))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header
import fetch_projects
COMMIT="8594af279030a76dbfd9000509df6734b2f4427f"
A={"stock":stock,"diagnostic":diag};CPS={"3.12.13":P(sys.executable),"3.9.25":P(os.environ["CP39"])}
ENTRIES={"hello":"1cc759534c1265dbb3e0a2820616e54c3d97570e","sortedcontainers":"82ad6ed254313e0b746d4ce2bd4c77321b67a860","click":"56251359ef3a12fe9a957a57eef83b566bf8fc29","wcwidth":"dc573c1c482e6e726caa03f7ee320fc507741530"}
LOCKS={"sortedcontainers":"25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88","click":"ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de","wcwidth":"72ea0c06399eb286d978fdedb6923a9eb47e1c486ce63e9b4e64fc18303972b5"}
env={k:v for k,v in os.environ.items() if not k.startswith(("RYUPY_","DOTNET_EventPipe","DOTNET_EnableEventPipe","PYTHONPATH","PYTHONWARNINGS","LD_DEBUG","LD_LIBRARY_PATH"))}
env.update(PYTHONHASHSEED="0",PYTHON_COLORS="0",PYTHONDONTWRITEBYTECODE="1")
def run(args,cwd=work,e=env,timeout=900):return sp.run([str(a) for a in args],cwd=cwd,env=e,capture_output=True,timeout=timeout)
def good(args,cwd=work,e=env,timeout=900):
    r=run(args,cwd,e,timeout);assert r.returncode==0,(args,r.stderr[-2000:],r.stdout[-2000:]);return r.stdout
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def git(p,*args):return good(["git","-C",p,*args]).decode().strip()
def save(n,d):(out/(n+".json")).write_text(json.dumps(d,indent=2,ensure_ascii=False)+"\n")
def raw(n,r):
    (out/(n+".stdout")).write_bytes(r.stdout);(out/(n+".stderr")).write_bytes(r.stderr)
    return {"exit":r.returncode,"stdout_B":len(r.stdout),"stdout_sha":digest(r.stdout),"stderr_B":len(r.stderr),"stderr_sha":digest(r.stderr),"stderr_tail":r.stderr.decode("utf-8","backslashreplace")[-800:]}
def result(r):return r.returncode,r.stdout,r.stderr
def clean(path,mode):
    path.mkdir();tmp=path/"tmp";tmp.mkdir()
    d=dict(PATH="",HOME=str(path),TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),LC_ALL="C.UTF-8",PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0",PYTHON_COLORS="0",NO_COLOR="1",PYTHONHOME="/absent",PYTHONPATH="/absent",DOTNET_ROOT="/absent")
    if mode=="jit":d["DOTNET_ROOT"]=str(P(shutil.which("dotnet")).resolve().parent)
    return d
assert sys.platform=="linux" and platform.machine()=="x86_64"
for v,p in CPS.items():assert good([p,"-IS","-c","import sys,platform;print(sys.implementation.name,platform.python_version())"]).decode().strip()=="cpython "+v
ids={};runtimes={}
for arm,repo in A.items():
    assert git(repo,"rev-parse","HEAD")==COMMIT and git(repo,"rev-parse","HEAD^{tree}")=="2b281ae74768cc3b4c8a2eb787dcc690fb6ba615"
    changes=git(repo,"diff","--name-only").splitlines()
    assert set(changes)==({"crates/ryupy-codegen-cil/src/assembly.rs","runtime/RyuPy.Runtime/PyModules.cs","runtime/RyuPy.Runtime/PyNativeModules.cs"} if arm=="diagnostic" else set())
    runtime_generated=repo/"runtime/RyuPy.Runtime/ColdCensus.cs"
    assert runtime_generated.is_file()==(arm=="diagnostic")
    payload,=list((repo/"target/release/build").glob("ryupy-driver-*/out/runtime_payload.rs"))
    line,=[x for x in payload.read_text().splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    runtime=P(json.loads(line.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
    assert runtime.is_file();runtimes[arm]=runtime
    ids[arm]={"commit":COMMIT,"tree":git(repo,"rev-parse","HEAD^{tree}"),"changes":{p:sha(repo/p) for p in changes},"runtime":sha(runtime),"cli":sha(repo/"target/release/ryupy"),"scratch_probe":sha(runtime_generated) if arm=="diagnostic" else None}
assert ids["stock"]["runtime"]!=ids["diagnostic"]["runtime"]
print("COLD_EXACT_IDENTITIES",json.dumps(ids),flush=True);save("identity",ids)
# Old real runtime host identity/order control, same original base/full APIs; observer is independent
# of the actual business entries. Diagnostic output is disabled here; all original outputs compare.
host_outputs={}
for arm,runtime in runtimes.items():
    h=work/("host-"+arm);shutil.copytree(harness/"host",h)
    build=run(["dotnet","build","Registry.csproj","-c","Release","-p:RuntimeDir="+str(runtime.parent)],h,timeout=300)
    raw("host-build-"+arm,build);assert build.returncode==0
    folder=h/"bin/Release/net10.0";assert sha(folder/"RyuPy.Runtime.dll")==sha(runtime)
    host_outputs[arm]={}
    for mode in ("base","full","order-base","order-full"):
        r=run(["dotnet",folder/"Registry.dll",mode],h,timeout=90);raw("host-"+arm+"-"+mode,r)
        assert r.returncode==0 and not r.stderr
        x=json.loads(r.stdout);assert all(x["identities"].values()) and all(v.startswith("PyModuleNotFoundError:") for v in x["absence"].values())
        host_outputs[arm][mode]=x
assert host_outputs["stock"]==host_outputs["diagnostic"]
save("host-registry-identity",host_outputs);print("COLD_ACTUAL_REGISTRY_PROVIDER_IDENTITY_EQUAL",len(host_outputs["stock"]["base"]["registry"]),len(host_outputs["stock"]["base"]["cache"]),flush=True)
# Read the actual emitted managed PE from both modes, not a compiler textual dump.
inspect=work/"inspect";shutil.copytree(harness/"inspect",inspect)
assert run(["dotnet","build","-c","Release"],inspect,timeout=180).returncode==0
pe_tool=inspect/"bin/Release/net10.0/Inspect.dll";assert pe_tool.is_file()
_,rows=load_inputs(stock)
locks={tuple(x.split("\t")[:2]):x.split("\t")[2:] for x in (stock/"tests/projects/lock.tsv").read_text().splitlines() if x and not x.startswith("#")}
def prepare(name):
    case=work/("input-"+name);case.mkdir();incs=[]
    if name=="hello":entry=stock/"tests/benchmarks/hello.py"
    else:
        row,=[r for r in rows if r["id"]==name];assert row["deps"]=="-"
        pkg,ver=row["pypi"],row["version"]
        filename,hash_,url=locks[pkg,ver];assert hash_==LOCKS[name] and urlparse(url).hostname=="files.pythonhosted.org"
        locked=case/"locked";(locked/"_dist").mkdir(parents=True)
        archive=locked/"_dist"/filename;assert fetch_projects.download(url,archive)==hash_
        fetch_projects.extract(archive,locked/(pkg+"-"+ver));audit_sources(stock,locked,[row])
        incs=[P(p) for p in source_dirs([row],locked)]
        entry=stock/"tests/projects"/row["entry"]
        print("COLD_ORIGINAL_LOCKED_SOURCE",name,ver,hash_,flush=True)
    assert git(stock,"hash-object",entry)==ENTRIES[name]
    copied=case/entry.name;shutil.copyfile(entry,copied)
    return case,copied,incs
def ilc_paths(folder,stem):
    rsp,=folder.rglob("*.ilc.rsp")
    txt=rsp.read_text(encoding="utf-8-sig")
    paths=[P(x.strip()[3:].strip('"')) for x in txt.splitlines() if x.strip().startswith("-r:")]
    runtime,=[p for p in paths if p.name=="RyuPy.Runtime.dll"]
    managed,=[p for p in folder.rglob(stem+".dll") if p.parent.name.startswith("attempt-")]
    assert (stem+".dll") in txt
    return runtime,managed,rsp
def parse_cold(path):
    d={"phase":{},"sig":{},"native":{},"register":[],"cached":[]}
    for row in path.read_text().splitlines():
        parts=row.split("\t");k=parts[0]
        if k=="status":assert parts==["status","ok"]
        else:
            name=bytes.fromhex(parts[1]).decode("utf-8")
            if k in ("register","cached"):d[k].append(name)
            else:assert name not in d[k];d[k][name]=[int(x) for x in parts[2:]]
    assert set(d["phase"])=={f"{p}:{s}" for p in ("system","signature_prelude","class_factories","run_main") for s in ("begin","end")}
    assert all(x[0]>=0 for x in d["sig"].values())
    return d
def pe_census(actual,kind,probe):
    fields={f["name"]:f["privateStatic"] for f in actual["fields"]}
    keys={label.split("|",1)[0]:label for label in probe["sig"]}
    assert len(keys)==len(probe["sig"])
    for field in keys:assert fields.get(field),("actual private field",field)
    refs=[r for r in actual["refs"] if r["kind"]=="field" and r["target"] in keys]
    rows={}
    for field,label in keys.items():
        subset=[r for r in refs if r["target"]==field];stores=[r for r in subset if r["op"]=="stsfld"]
        assert len(stores)==1 and stores[0]["from"]=="__init_functions",(field,stores)
        cold=[r for r in subset if r["op"]=="ldsfld" and r["from"]=="__init_functions"]
        ordinary=[r for r in subset if r not in cold and r not in stores]
        if kind=="stock":rows[field]={"cold_reads":len(cold),"other":ordinary}
        else:
            wrappers=[r for r in ordinary if r["op"]=="ldsfld" and r["from"].startswith("__cold_sig_read_")]
            outside=[r for r in ordinary if r not in wrappers]
            assert len(wrappers)==1,(field,wrappers)
            callers=[r for r in actual["refs"] if r["kind"]=="method" and r["target"]==wrappers[0]["from"]]
            rows[field]={"cold_reads":len(cold),"wrapped_sites":len(callers),"unknown":outside}
    return rows
def report_probe(d,pe_stock,pe_diag):
    st=pe_census(pe_stock,"stock",d);di=pe_census(pe_diag,"diagnostic",d)
    phases={p:d["phase"][p+":end"][0]-d["phase"][p+":begin"][0] for p in ("system","signature_prelude","class_factories","run_main")}
    jitted={p:d["phase"][p+":end"][1]-d["phase"][p+":begin"][1] for p in phases}
    unknown=[]
    unconsumed=[]
    for label,values in d["sig"].items():
        f=label.split("|",1)[0]
        assert st[f]["cold_reads"]==di[f]["cold_reads"]
        if di[f]["unknown"] or len(st[f]["other"])!=di[f]["wrapped_sites"] or any(r["op"]!="ldsfld" for r in st[f]["other"]):
            unknown.append(f)
        elif values[1]==0:unconsumed.append(label)
    # Factory interval is observation only, not proof whole interval removable.
    # Direct getters don't include hidden/shared/nativeStore identities: those remain unknown.
    direct={k:v for k,v in d["native"].items() if v[0]>=0 and v[1]>=0}
    unread={k:v for k,v in direct.items() if not v[3] and not v[4] and k not in d["cached"]}
    return {"phase_alloc_bytes":phases,"phase_jit_compilations":jitted,"registered_count":len(d["register"]),"cached_count":len(d["cached"]),"native_materialized":sum(v[1]>=0 for v in d["native"].values()),"native_direct_observed_count":len(direct),"direct_factory_unread_unloaded_upper_bound_B":sum(v[0] for v in unread.values()),"direct_factory_unread_unloaded_names":list(unread),"signature_slots":len(d["sig"]),"signature_observed_consumed":sum(x[1]>0 for x in d["sig"].values()),"signature_unknown_fields":unknown,"signature_no_observed_external_field_reads":len(unconsumed),"signature_construction_span_upper_bound_B":sum(d["sig"][k][0] for k in unconsumed),"signature_all_construction_span_B":sum(v[0] for v in d["sig"].values()),"not_removable_proven":True}
fail=[];all_results={}
for name in ENTRIES:
    try:
        source,entry,incs=prepare(name)
        cp_env=clean(work/("cp-"+name),"cp")
        cp_env["PYTHONPATH"]=os.pathsep.join(map(str,incs))
        refs=[]
        for v,p in CPS.items():
            r=run([p,"-SB",entry],source,cp_env,90);raw(name+"-CP-"+v,r);assert r.returncode==0 and not r.stderr,raw(name+"-CP-"+v,r)
            refs.append(result(r))
        assert refs[0]==refs[1];oracle=refs[0]
        targets={};metadata={}
        for arm,repo in A.items():
            src=work/(name+"-compiler-"+arm);shutil.copytree(source,src)
            ent=src/entry.name;assert sha(ent)==sha(entry)
            includes=[src/p.relative_to(source) for p in incs]
            for mode in ("jit","aot"):
                tag=name+"-"+arm+"-"+mode
                built=src/mode;cmd=[repo/"target/release/ryupy","--native","build",ent,"-o",built,*[x for p in includes for x in ("-I",p)]]
                if mode=="aot":cmd.append("--aot")
                r=run(cmd,src,env,1200);receipt=raw(tag+"-build",r);assert r.returncode==0,receipt
                dist=built/(entry.stem+".dist") if mode=="aot" else built;exe=dist/entry.stem
                assert exe.is_file();image_header(exe,"linux-x64")
                if mode=="aot":
                    runtime,assembly,rsp=ilc_paths(built,entry.stem);(out/(tag+".ilc.rsp")).write_bytes(rsp.read_bytes())
                    assert not any(p.suffix in (".py",".pyc",".pyd") for p in dist.rglob("*"))
                else:
                    runtime,=dist.rglob("RyuPy.Runtime.dll");assembly,=dist.rglob(entry.stem+".dll")
                assert sha(runtime)==ids[arm]["runtime"] and not any(p.name.lower().startswith(("libpython","ryupy.cpython")) or p.name=="cpython-provider.json" for p in dist.rglob("*"))
                pe=json.loads(good(["dotnet",pe_tool,assembly],timeout=90));save(tag+"-PE",pe)
                metadata[arm,mode]={"entry":sha(exe),"actual_runtime":sha(runtime),"managed_PE":sha(assembly),"pe":pe}
                moved=work/("移 release "+tag);shutil.copytree(dist,moved);targets[arm,mode]=moved/entry.stem
            shutil.rmtree(src);assert not src.exists()
        rows={}
        for mode in ("jit","aot"):
            mode_rows=[]
            for i in range(3):
                probes={}
                for arm in ("stock","diagnostic"):
                    tag=name+"-"+arm+"-"+mode+"-"+str(i)
                    e=clean(work/("home-"+tag),mode)
                    stats=out/(tag+".stats.json");e["RYUPY_STATS"]=str(stats)
                    obs=out/(tag+".tsv")
                    if arm=="diagnostic":e["RYUPY_COLD_CENSUS"]=str(obs)
                    r=run([targets[arm,mode]],work,e,120);receipt=raw(tag,r);assert result(r)==oracle,(tag,receipt)
                    s=json.loads(stats.read_bytes());assert s["jit_methods"]==0 if mode=="aot" else s["jit_methods"]>0
                    if arm=="diagnostic":
                        d=parse_cold(obs)
                        # Actual runtime full registration keys and order at startup are independently
                        # checked via observer host; no cache proxy gives a purity/absence proof.
                        probes[arm]=report_probe(d,metadata["stock",mode]["pe"],metadata["diagnostic",mode]["pe"])
                    else:assert not obs.exists();probes[arm]={"stock_alloc_bytes":s["alloc_bytes"],"stock_jit_methods":s["jit_methods"]}
                mode_rows.append(probes)
                print("COLD_ACTUAL_CASE",name,mode,i,json.dumps(probes,ensure_ascii=False),flush=True)
            rows[mode]=mode_rows
        # Actual NativeAOT loader only; no timing or memory claims.
        for arm in A:
            tag=name+"-"+arm+"-aot-loader";e=clean(work/("home-"+tag),"aot");e["LD_DEBUG"]="libs"
            r=run([targets[arm,"aot"]],work,e,120);raw(tag,r)
            assert (r.returncode,r.stdout)==oracle[:2]
            assert b"calling init:" in r.stderr and not re.search(rb"(libpython|libcoreclr|libhostfxr)",r.stderr,re.I)
        all_results[name]={"oracle_sha":digest(oracle[1]),"oracle_B":len(oracle[1]),"products":{a+"-"+m:{k:v for k,v in meta.items() if k!="pe"} for (a,m),meta in metadata.items()},"source_removed":True,"actual":rows}
        save("partial",all_results)
    except Exception as exc:
        fail.append((name,repr(exc)));traceback.print_exc();print("COLD_HOLD",name,repr(exc),flush=True)
save("final",{"results":all_results,"failures":fail,"no_speed_rss_or_product":True,"no_claim_diag_alloc_equals_stock":True})
assert not fail and len(all_results)==4,fail
