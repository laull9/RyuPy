"""Same-image Random activation observation, fixed frozen forwarding bank. Outside repo. -ISB CPython 3.12.13 Linux x64."""
import ast, sys, subprocess, os, json, shutil, hashlib, re, traceback, tempfile, runpy
from types import SimpleNamespace
from pathlib import Path
ROOT, ARCH, OUT = [Path(x).resolve() for x in sys.argv[1:4]]
CHECK = sys.argv[4:] == ["--oracle"]
assert CHECK or sys.argv[4:] == []
assert __debug__ and sys.version_info[:3] == (3,12,13)
sys.path.insert(0,str(ROOT / "tests"))
from fetch_projects import extract
from project_gate_contract import audit_sources, load_inputs
from run_projects_onefile import build_status, host_rid, candidate_identity, run_process, streams, verified_native
assert host_rid()=="linux-x64"
rev="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
digest=lambda b:hashlib.sha256(b).hexdigest()
assert ARCH.name=="networkx-3.3.tar.gz"
assert digest(ARCH.read_bytes())=="0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9"
assert not OUT.is_relative_to(ROOT)
OUT.mkdir()
[project]=[p for p in load_inputs(ROOT)[1] if p["id"]=="networkx"]
entry=ROOT/"tests/projects"/project["entry"]
assert digest(entry.read_bytes())=="c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658"
store=OUT/"inputs"
(store/"_dist").mkdir(parents=True)
shutil.copyfile(ARCH,store/"_dist"/ARCH.name)
extract(store/"_dist"/ARCH.name,store/"networkx-3.3")
files,[path]=audit_sources(ROOT,store,[project])

BANK={"schema": 1, "module": "networkx.utils.decorators", "source_sha256": "78c59c1c5a28089f8e5ad95f0c711ebd114d63c0f38a13f85c0ea676a86c9a82", "merge_offset": 27198, "compile_offset": 32597, "exec_offset": 32637, "bodies": ["def argmap_shortest_path_1(G, source, target, weight, method, *, backend, **backend_kwargs):\n \n return argmap_shortest_path_2(G, source, target, weight, method, backend = backend, **backend_kwargs)#", "def argmap_bidirectional_shortest_path_5(G, source, target, *, backend, **backend_kwargs):\n \n return argmap_bidirectional_shortest_path_6(G, source, target, backend = backend, **backend_kwargs)#"]}
OBSERVER=r"""
import sys, pathlib, hashlib, json, runpy, contextlib, io, ast
root=pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
owner=root/'networkx/utils/decorators.py'
entry=pathlib.Path(sys.argv[2])
data=owner.read_bytes()
assert hashlib.sha256(entry.read_bytes()).hexdigest()=='c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658'
def off(n):
    [e]=[e for e in ast.walk(ast.parse(data)) if isinstance(e,ast.Call) and e.lineno==n]
    return sum(map(len,data.splitlines(True)[:n-1]))+e.col_offset
bank=dict(schema=1,module='networkx.utils.decorators',source_sha256=hashlib.sha256(data).hexdigest(),merge_offset=off(763),compile_offset=off(916),exec_offset=off(917),bodies=[])
history=[]
pending={}
subjects=[]
donors=[]
origins=[]
entry_names=[]
phase='cold'
def watch(f,event,arg):
    if event=='call' and f.f_code.co_filename.startswith("<class 'networkx.utils.decorators.argmap'>"):
        entry_names.append((phase,f.f_code.co_name))
    if f.f_code.co_filename!=str(owner): return
    if f.f_code.co_qualname=='argmap._lazy_compile':
        fn=f.f_locals['func']
        if event=='call':
            pending[id(f)]=(fn,fn.__code__,fn.__dict__,fn.__globals__,fn.__defaults__,fn.__kwdefaults__)
        elif event=='return':
            old,code,d,g,defaults,kw=pending.pop(id(f))
            donor=f.f_locals['real_func']
            assert arg is fn is old is fn.__kwdefaults__['_argmap__wrapper']
            assert fn.__code__ is donor.__code__ and fn.__code__ is not code
            assert d is fn.__dict__ and g is fn.__globals__ and g is not donor.__globals__
            assert defaults is fn.__defaults__ and kw is fn.__kwdefaults__
            assert all(g[k] is v for k,v in donor.__globals__.items())
            assert fn._code==donor._code and not fn.__closure__
            target=ast.parse(fn._code).body[0].body[0].value.func.id
            assert g is sys.modules['networkx.utils.decorators'].__dict__
            callee=g[target]
            origins.append((fn.__module__,fn.__qualname__,target,type(callee).__module__,type(callee).__qualname__,callee is fn.__wrapped__,sorted(donor.__globals__)))
            subjects.append((fn,fn.__code__,fn.__dict__,fn.__kwdefaults__,fn.__defaults__,g,target,callee))
            donors.append(donor)
            history.append([fn.__name__,fn.__code__.co_name,sorted(kw),fn.__code__.co_filename])
    if f.f_code.co_qualname=='argmap.compile' and event=='return':
        source=arg._code
        assert f.f_locals['code']==source
        bank['bodies'].append(source)
out=io.StringIO()
with contextlib.redirect_stdout(out):
    sys.setprofile(watch)
    ns=runpy.run_path(str(entry),run_name='__main__')
    phase='warm'
    assert ns['nx'].shortest_path(ns['graph'],'a','c')==['a','b','c']
    sys.setprofile(None)
assert hashlib.sha256(out.getvalue().encode()).hexdigest()=='545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6'
assert len(history)==len(bank['bodies'])==2 and not pending
for fn,code,d,kw,defaults,g,target,callee in subjects:
    assert getattr(ns['nx'],fn.__name__) is fn
    assert fn.__code__ is code and fn.__dict__ is d and fn.__kwdefaults__ is kw and fn.__defaults__ is defaults
    assert fn.__globals__ is g and g[target] is callee
assert subjects[0][1] is not subjects[1][1]
assert subjects[0][5] is subjects[1][5] and donors[0].__globals__ is not donors[1].__globals__
assert entry_names==[(state,n) for state,seq in [('cold',['<module>',history[0][1],'<module>',history[1][1]]),('warm',[history[0][1],history[1][1]])] for n in seq]
assert all(x[3:6]==("networkx.utils.backends","_dispatchable",True) for x in origins)
import random, _random
from networkx.utils.misc import PythonRandomViaNumpyBits as cls
assert cls.__mro__ == (cls,random.Random,_random.Random,object)
assert cls.__dict__['_randbelow'] is random.Random._randbelow_with_getrandbits
assert "numpy" not in sys.modules
print(json.dumps(dict(bank=bank,origins=origins,events=entry_names,swaps=history,
    random_mro=[(k.__module__,k.__name__) for k in cls.__mro__],random_route="bits")))

"""

def save(name,data):
    (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False))
assert len(files["networkx==3.3"]["files"])==878
# The recorded source is data only. Never evaluate bank contents in this harness.
observed=[]
for label,python in (("cp12",sys.executable),("cp13",os.environ["NX_CP13"])):
    pyver=subprocess.check_output([python,"-ISB","-c","import sys;print(sys.version.split()[0])"],text=True).strip()
    assert pyver==("3.12.13" if label=="cp12" else "3.13.5")
    p=subprocess.run([python,"-ISB","-c",OBSERVER,path,entry],cwd=OUT,capture_output=True,timeout=90)
    (OUT/(label+".stderr")).write_bytes(p.stderr)
    assert p.returncode==0 and not p.stderr
    row=json.loads(p.stdout)
    assert row["bank"]==BANK
    observed.append(row)
    save(label+".json",row)
assert observed[0]==observed[1]
audit_sources(ROOT,store,[project])
print("CP identities, owner digest, site offsets, two cold swaps and warm reuse verified",flush=True)

misc=Path(path)/"networkx/utils/misc.py"
MISC="8321c188d6030898d85f5ab9f6a0be0ee582a299cddf84f7c0477f7a71fdf2c9"
assert digest(misc.read_bytes())==MISC
[node]=[n for n in ast.parse(misc.read_bytes()).body if isinstance(n,ast.ClassDef) and n.name=="PythonRandomViaNumpyBits"]
assert node.lineno==277 and not node.decorator_list and not node.keywords
assert [ast.unparse(base) for base in node.bases]==["random.Random"]
assert [n.name for n in node.body[1:]]==["__init__","random","getrandbits","getstate","setstate","seed"]
assert all(isinstance(n,ast.FunctionDef) and not n.decorator_list for n in node.body[1:])
if CHECK: sys.exit(0)
assert Path.cwd()==ROOT
REV=rev
FEATURE="native-linked-diamond,native-dataclass-templates,native-forward,native-module-subclass,native-uuid-values,native-random-layout"
RANDOM="RYUPY_TEST_RANDOM_LAYOUT"
UUID_FLAG="RYUPY_TEST_UUID_VALUES"
for key in [UUID_FLAG,RANDOM,"RYUPY_RUNTIME_DIR","RYUPY_TEST_CIL_ENTRIES"]:
    assert key not in os.environ
variant="same-image native Random OFF/ON (UUID always active)"
signed=Path(os.environ["RANDOM_OVERLAY"])
assert digest(signed.read_bytes())=="a85a913ae6245bd8c272111fe7f31e0b154636a38f2a9c6eedeb118369b9b20e"
# Reuse only the already qualified exact scratch transform. No cross-run cache, model or prepared runtime.
overlay=runpy.run_path(str(signed))
git,sha,check_source,BEFORE,AFTER=[overlay[k] for k in ("git","sha","check_source","BEFORE","AFTER")]
assert git("rev-parse","HEAD")==rev and not git("status","--porcelain")
assert subprocess.check_output(["dotnet","--version"],text=True).strip()=="10.0.403"
assert subprocess.check_output(["rustc","--version"],text=True).startswith("rustc 1.99.1 ")
report=dict(variant=variant,base=rev,carrier=os.environ["GITHUB_SHA"],tree=git("rev-parse","HEAD^{tree}"),
            overlay=sha(signed),runtime_changes=AFTER,sample=sha(entry),misc=MISC,
            prior_random={"run":49225849732,"artifact":16723058151,"zip":"c3d97eb2f549ca9437c817be895cd58b34cd3f8587f85202158b6e2c093eb429"},
            prior_uuid={"run":49222909469,"artifact":16722175976,"zip":"a3ac4edae03fa86188332aae4c3a79e9a0962652f8365604ba702d8a66aa878d"},
            complete=False,arms={})
save("summary.json",report)
check_source(BEFORE)
overlay["apply"]()
check_source(AFTER)
(OUT/"overlay.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
shutil.copyfile("runtime/RyuPy.Runtime/PyRandomLayout.cs",OUT/"PyRandomLayout.cs")
def bundle():
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--features",FEATURE,"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save("summary.json",report)
    log=OUT/"cargo.jsonl"
    with log.open("wb") as stream:
        subprocess.run(cargo,stdout=stream,check=True,timeout=1800)
    rows=[json.loads(x) for x in log.read_text().splitlines()]
    assert rows[-1]["reason"]=="build-finished" and rows[-1]["success"]
    [clirow]=[r for r in rows if r.get("executable") and r["target"]["name"]=="ryupy"]
    cli=Path(clirow["executable"]).resolve(strict=True)
    assert cli==target/"debug/ryupy"
    [driver]=[r for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]=="ryupy_driver"]
    for key,row in [("cli",clirow),("driver",driver)]:
        report[key+"_features"]=row["features"]
        assert set(row["features"])==set(FEATURE.split(","))|({"native-abc-views"} if key=="driver" else set()),row["features"]
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"FinalizeRandom\x00" in blob and b"CilEntryProbe\x00" in blob
    assert b"FinalizeModuleLayout\x00" in blob and b"PyUuid\x00" in blob
    for key,expected in {"ryupy_mir":{"native-abc-views","native-dataclass-templates","native-forward"},
                         "ryupy_hir":{"native-dataclass-templates","native-forward"}}.items():
        [actual]=[r["features"] for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]==key]
        assert set(actual)==expected,actual
        report[key+"_features"]=actual
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    check_source(AFTER)
    assert git("rev-parse","HEAD")==REV
    assert set(git("diff","--name-only").splitlines())==set(BEFORE)
    assert set(git("ls-files","--others","--exclude-standard").splitlines())==set(AFTER)-set(BEFORE)
    save("summary.json",report)


bundle()
env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT",
        "MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
# Recheck the exact same ordinary-user fixture under the combined compiler and activations.
with tempfile.TemporaryDirectory(prefix="random-body-") as wd:
    body=Path(wd)/"entry.py"
    body.write_text(overlay["SOURCE"]["entry"])
    assert sha(body)=="444e4e8a9f15e68bbf4a5701775fe11b9939fc2d82a07077479d9cae2d21843d"
    proof=OUT/"user.jsonl"
    active={**env,RANDOM:"1",UUID_FLAG:"1","RYUPY_TEST_CIL_ENTRIES":str(proof)}
    run_process([cli,"--native","run",body],body.parent,active,OUT/"user",180,OUT)
    assert streams(OUT,"user")== (overlay["EXPECTED"]["entry"].encode(),b"")
    assert sha(body.parent/"__pycache__/entry/internal/RyuPy.Runtime.dll")==report["runtime_sha256"]
    report["user_calls"]=overlay["verify_calls"](overlay["entries"](proof))
    save("summary.json",report)
GUARD="NotImplementedError: runtime bases currently require an ordinary user class; special classes and metaclass protocols are not supported"
def ilc_witness(build,log,main,evidence,source_sha=MISC):
    [pe]=[Path(line.partition("：")[2]) for line in log.splitlines() if line.startswith("CIL 中间产物：")]
    assert pe.name==main.stem+".dll" and pe.resolve(strict=True).is_relative_to(build)
    staged=pe.parent/"RyuPy.Runtime.dll"
    assert digest(staged.read_bytes())==report["runtime_sha256"]
    [rsp]=[p for p in build.rglob("*.ilc.rsp") if p.name.startswith("RyuPyAotHost_")]
    [host]=[p for p in rsp.parents if p.is_relative_to(build) and (p/"Host.csproj").is_file()]
    assert subprocess.check_output(["dotnet","--version"],cwd=host,text=True,env=env).strip()=="10.0.403"
    if (host/"sdk.version").exists():
        assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.403"
    shutil.copyfile(rsp,evidence/"actual.ilc.rsp")
    inputs={}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg=line.strip()
        if not arg.startswith("-r:"):
            continue
        item=Path(arg[3:].strip('"'))
        if item.name not in (pe.name,staged.name):
            continue
        assert item.name not in inputs
        actual=host/item
        assert actual.is_file() and not actual.is_symlink()
        sha=digest(actual.read_bytes())
        assert sha==digest((pe.parent/item.name).read_bytes())
        inputs[item.name]={"ref":str(actual),"sha256":sha}
    assert set(inputs)=={pe.name,staged.name}
    witness=dict(inputs=inputs,rsp_sha256=digest(rsp.read_bytes()),managed=digest(pe.read_bytes()),
                 runtime=report["runtime_sha256"],source_sha256=source_sha)
    (evidence/"ilc.json").write_text(json.dumps(witness,indent=2))
    return witness


def provider_observation(target,evidence,exitcode,streams_ref):
    # Separate loader run, no CIL instrumentation. Retain both feature activations.
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        binary=root/target.name
        shutil.copy2(target,binary)
        child={"HOME":folder,"TMPDIR":folder,"PATH":"","LC_ALL":"C.UTF-8",
               RANDOM:"1",UUID_FLAG:"1","LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(root/"loader")}
        p=run_process([binary],root,child,evidence/"loaded",90,evidence,check=False)
        raw=b"".join(log.read_bytes() for log in root.glob("loader.*"))
        (evidence/"loader.log").write_bytes(raw)
        assert not p["failure"] and p["exit"]==exitcode and streams(evidence,"loaded")==streams_ref
        assert b"transferring control:" in raw and b"libc.so" in raw
        assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))


def deny_random(target,dest,clean,receipt,evidence,warm):
    assert RANDOM not in clean and clean[UUID_FLAG]=='1' and not receipt.exists()
    sha=digest(target.read_bytes())
    result=run_process([target],dest,clean,evidence/"off",90,evidence,check=False)
    actual=streams(evidence,"off")
    assert not result["failure"] and result["exit"]==1 and not actual[0]
    expected_trace=('Traceback (most recent call last):\n'+
        ('  File "warm.py", line 1, in <module>\n' if warm else '')+
        '  File "networkx_sample.py", line 2, in <module>\n'
        '  File "__init__.py", line 19, in <module>\n'
        '  File "__init__.py", line 1, in <module>\n'
        '  File "misc.py", line 277, in <module>\n'+GUARD+'\n').encode()
    assert actual[1]==expected_trace,actual
    receipt.rename(evidence/"off.jsonl")
    rows=[json.loads(l) for l in (evidence/"off.jsonl").read_text().splitlines()]
    expected=["__main__"]+(["networkx_sample"] if warm else [])+[
        "networkx","networkx.lazy_imports","networkx.exception","networkx.utils","networkx.utils.misc"]
    assert [r["module"] for r in rows if r["kind"]=="module"]==expected
    assert len(rows)==len(expected)
    assert digest(target.read_bytes())==sha
    return dict(image=sha,modules=expected,exit=1,first="misc.py:277 Random not activated")

def execute(label):
    evidence=OUT/label
    evidence.mkdir()
    warm=label=="warm"
    with tempfile.TemporaryDirectory(prefix="nx-case-") as temp:
        work=Path(temp)
        source=work/"source"
        shutil.copytree(store,source)
        _,[pkg]=audit_sources(ROOT,source,[project])
        main=work/entry.name
        shutil.copyfile(entry,main)
        if warm:
            main=work/"warm.py"
            main.write_text('from networkx_sample import nx, graph\nprint(nx.shortest_path(graph, "a", "c"))\n')
        cp_env=dict(env,PYTHONPATH=pkg,PYTHONHASHSEED="0",PYTHON_COLORS="0")
        run_process([sys.executable,"-SB",main],work,cp_env,evidence/"cp",90,evidence)
        cp=streams(evidence,"cp")
        assert not cp[1]
        if warm:
            assert cp[0]==(OUT/"cold/cp.stdout").read_bytes()+b"['a', 'b', 'c']\n"
        else:
            assert digest(cp[0])=="545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6"
        build=work/"build"
        command=[cli,"--native"]
        if label!="control":
            bank_path=work/"forward.json"
            bank_path.write_text(json.dumps(BANK))
            command.extend(["--frozen-forward-plan",bank_path])
        command.extend(["build",main,"--onefile","-o",build,"-I",pkg])
        result=run_process(command,work,env,evidence/"build",900,evidence,check=False)
        raw,err=streams(evidence,"build")
        status,diag=build_status(result,err)
        log=err.decode(errors="replace")
        if status!="built":
            blocks=re.split(r"(?m)(?=^\[E\d{4}\] Error:)",log)
            first=next((b for b in blocks if b.startswith("[E")),log)
            return dict(status=status,detail=diag,phase="build",first=first[:1400],
                        locations=re.findall(r"networkx/[\w./]+\.py:\d+:\d+",log),
                        bank_selected=False if label=="control" else None)
        witness=ilc_witness(build,log,main,evidence)
        witness.update(entry=sha(main),sample=sha(work/entry.name))
        assert witness["sample"]==report["sample"]
        exe=verified_native(build,SimpleNamespace(name=main.stem),err,mode="onefile")
        assert exe.parent==build/(main.stem+".onefile") and list(exe.parent.iterdir())==[exe]
        dist=build/(main.stem+".dist")
        assert dist.is_dir() and not any(
            p.name.lower().startswith(("libpython","cpython-provider","ryupy.cpython"))
            or p.suffix.lower() in (".py",".pyc") or p.name=="forward.json" for p in dist.rglob("*"))
        audit_sources(ROOT,source,[project])
        with tempfile.TemporaryDirectory(prefix="冷启动 NX ") as relocated:
            dest=Path(relocated)
            target=dest/exe.name
            shutil.copy2(exe,target)
            shutil.rmtree(work)
            assert not work.exists() and list(dest.iterdir())==[target]
            receipt=evidence/"entries.jsonl"
            clean=dict(PATH="",LC_ALL="C.UTF-8",HOME=relocated,TMPDIR=relocated,
                       RYUPY_TEST_CIL_ENTRIES=str(receipt))
            clean[UUID_FLAG]="1"
            off=deny_random(target,dest,clean,receipt,evidence,warm)
            active=dict(clean,**{RANDOM:"1"})
            assert set(active.items())-set(clean.items())=={(RANDOM,"1")}
            native=run_process([target],dest,active,evidence/"native",90,evidence,check=False)
            assert digest(target.read_bytes())==off["image"]
            actual=streams(evidence,"native")
            events=[json.loads(l) for l in receipt.read_text().splitlines()] if receipt.exists() else []
            calls=[e for e in events if e["kind"]=="native-template"]
            modules=[x.get("module") for x in events if x.get("kind")=="module"]
            row=dict(off=off,modules=modules,ilc=witness,phase="moved-execution",exit=native["exit"],failure=native["failure"],
                     first_error=actual[1].decode(errors="replace")[:1500],template_calls=calls,
                     event_count=len(events),last_events=events[-6:],sha256=digest(target.read_bytes()))
            if native["failure"] or native["exit"] not in (0,1):
                return dict(row,status="native-infrastructure-error")
            save(label+"/activated.json",row)
            provider_observation(target,evidence,native["exit"],actual)
            row["loader"]="no Python provider load observed"
            row["random_class_calls"]=[e for e in events if e.get("module")=="networkx.utils.misc" and (e.get("qualname") or "").startswith("PythonRandomViaNumpyBits.")]
            row["unknown"]=sum(e.get("kind")=="unknown" for e in events)
            row["last_trace_location"]=re.findall(r'File "([^"]+)", line (\d+)',row["first_error"])[-1:]
            if native["exit"]!=0 or cp!=actual:
                return dict(row,status="native-mismatch")
            want=[dict(kind="native-template",module=BANK["module"],function=fn,target=tgt)
                  for fn,tgt in (("argmap_shortest_path_1","argmap_shortest_path_2"),
                                 ("argmap_bidirectional_shortest_path_5","argmap_bidirectional_shortest_path_6"))]
            assert [*modules[:len(off["modules"])]]==off["modules"]
            assert calls==want*(2 if warm else 1)
            return dict(row,status="matched-probed")

for label in ("control","cold","warm"):
    try:
        row=execute(label)
    except Exception as e:
        traceback.print_exc()
        row=dict(status="invalid-evidence",detail=str(e))
    report["arms"][label]=row
    save("summary.json",report)
    print(label,json.dumps(row,ensure_ascii=False)[:1800],flush=True)
check_source(AFTER)
assert sha(cli)==report["cli_sha256"]
audit_sources(ROOT,store,[project])
control=report["arms"]["control"]
control_ok=(control["status"]=="unsupported" and
            {"networkx/utils/decorators.py:916:20","networkx/utils/decorators.py:917:9"}<=set(control["locations"]))
matched=all(report["arms"][k]["status"]=="matched-probed" for k in ("cold","warm"))
report.update(complete=control_ok and matched,control_ok=control_ok,both_matched=matched)
save("summary.json",report)
with open(os.environ.get("GITHUB_STEP_SUMMARY",OUT/"summary.md"),"a") as md:
    print("### "+variant,file=md)
    for label,row in report["arms"].items():
        print("*",label,row["status"],row.get("last_trace_location",row.get("locations",[])[:2]),"thunks",len(row.get("template_calls",[])),file=md)
    print("Original package; scratch runtime, not product promotion. Importing a class is not a successful call to it.",file=md)
sys.exit(0 if report["complete"] else 1)
