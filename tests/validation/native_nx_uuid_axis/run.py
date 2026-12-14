"""Same-image UUID activation observation, fixed frozen forwarding bank. Outside repo. -ISB CPython 3.12.13 Linux x64."""
import sys, subprocess, os, json, shutil, hashlib, re, traceback, tempfile, runpy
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
print(json.dumps(dict(bank=bank,origins=origins,events=entry_names,swaps=history)))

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
if CHECK: sys.exit(0)
identity=candidate_identity(ROOT)
assert identity["head"]==rev and not identity["status"]
assert subprocess.check_output(["dotnet","--version"],cwd=ROOT,text=True).strip()=="10.0.403"
cli=Path(os.environ["NX_CLI"]).resolve(strict=True)
runtime=Path(os.environ["RYUPY_RUNTIME_DIR"]).resolve(strict=True)
records=[json.loads(l) for l in (OUT.parent/"cargo.jsonl").read_text().splitlines()]
assert records[-1]["reason"]=="build-finished" and records[-1]["success"]
assert [Path(x["executable"]) for x in records if x.get("executable") and x["target"]["name"]=="ryupy"]==[cli]
flags={}
for crate in ("ryupy_driver","ryupy_mir","ryupy_hir"):
    [features]=[x["features"] for x in records if x.get("reason")=="compiler-artifact" and x["target"]["name"]==crate]
    assert {"native-forward","native-dataclass-templates"}<=set(features)
    assert not {"native-class-private","native-declared-slots"}.intersection(features)
    flags[crate]=features
assert {"native-abc-views","native-linked-diamond"}<=set(flags["ryupy_driver"])
variant="same-image UUID off/on"
trial=True
assert ("native-module-subclass" in flags["ryupy_driver"])==trial
assert (b"FinalizeModuleLayout\x00" in (runtime/"RyuPy.Runtime.dll").read_bytes())==trial
report=dict(variant=variant,head=rev,flags=flags,cli_sha256=digest(cli.read_bytes()),
            runtime_sha256=digest((runtime/"RyuPy.Runtime.dll").read_bytes()),complete=False,
            label="instrumented NativeAOT; bounded template is not user CIL",arms={})
save("summary.json",report)
env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","RYUPY_RUNTIME_DIR",
        "MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
generic=ROOT/"tests/aot/frozen_forward"


def generic_gate():
    subprocess.run([sys.executable,"-ISB",generic/"gate.py","--mode","onefile","--cli",cli,
                    "--evidence",OUT/"generic"],cwd=ROOT,check=True,env=env,timeout=1200)
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)
        for name in ("dispatch.py","bank.json","unlisted.py"):
            shutil.copyfile(generic/name,work/name)
        for tag,plan,detail in (
            ("unauthorized",work/"bank.json",b"unsupported frozen forwarding unregistered source"),
            ("changed",work/"bad.json",b"unsupported frozen-forward projection")):
            if tag=="changed":
                invalid=BANK["bodies"][0].replace("_2(G, source,","_2(source, G,")
                assert invalid!=BANK["bodies"][0]
                plan.write_text(json.dumps(dict(BANK,bodies=[invalid])))
            p=run_process([cli,"--native","--frozen-forward-plan",plan,"run",work/"unlisted.py"],
                          work,env,OUT/tag,180,OUT,check=False)
            out,err=streams(OUT,tag)
            assert not p["failure"] and p["exit"]==1 and not out and detail in err
    return "moved-generic-matched-and-both-rejections-verified"

PROBE="import sys\nimport types\nfrom types import ModuleType as Root\nfrom lazy_imports import DelayedImportErrorModule as Deferred\nAlias = Root\nclass Local(Alias):\n    def __init__(self, tag, name):\n        self.tag = tag\n        super().__init__(name)\n    def __getattr__(self, key):\n        return self.tag, key\nAlias = object\na = Local(7, \"axis_xyz\")\nb = Local(8, \"axis_xyz\")\nprint(Root is types.ModuleType, Local.__bases__ == (Root,), type(a) is Local)\nprint(a.__dict__ is not b.__dict__, \"axis_xyz\" in sys.modules, a.key, b.key)\nprint(Deferred.__base__ is Root, Deferred.__mro__ == (Deferred, Root, object))\nmeta = {\"spec\":\"missing_x\", \"filename\":\"caller.py\", \"lineno\":9, \"function\":\"run\", \"code_context\":[\"  import missing_x\\n\"]}\nm = Deferred(meta, \"deferred_xyz\")\nprint(type(m) is Deferred, isinstance(m, Root), \"deferred_xyz\" in sys.modules)\nfor i in range(2):\n    try:\n        m.missing\n    except ModuleNotFoundError as e:\n        print(str(e))\n    meta[\"lineno\"] = 27\nprint(\"private-observation\", \"_DelayedImportErrorModule__frame_data\" in m.__dict__, \"__frame_data\" in m.__dict__)\n"

LAZY="b58c4fd77b59de9f3e421fbe31ecb865766a4215a04006c8ef1601651ac1cf0d"
GUARD="NotImplementedError: runtime bases currently require an ordinary user class"
module_source=Path(path)/"networkx/lazy_imports.py"
assert digest(module_source.read_bytes())==LAZY
assert module_source.read_bytes().splitlines()[81]==b"class DelayedImportErrorModule(types.ModuleType):"
def ilc_witness(build,log,main,evidence,source_sha=LAZY):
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

def module_case():
    folder=OUT/"layout"
    folder.mkdir()
    with tempfile.TemporaryDirectory(prefix="layout-") as td:
        w=Path(td)
        shutil.copyfile(module_source,w/"lazy_imports.py")
        script=w/"layout_entry.py"
        script.write_text(PROBE)
        for label,python in (("cp12",sys.executable),("cp13",os.environ["NX_CP13"])):
            run_process([python,"-SB",script],w,env,folder/label,60,folder)
        expected=streams(folder,"cp12")
        assert streams(folder,"cp13")==expected and not expected[1]
        receipts=folder/"jit.jsonl"
        status=run_process([cli,"--native","run",script],w,
                           dict(env,RYUPY_TEST_CIL_ENTRIES=str(receipts)),folder/"jit",180,folder,check=False)
        stdout,stderr=streams(folder,"jit")
        assert not status["failure"] and digest((w/"lazy_imports.py").read_bytes())==LAZY
        managed=w/"__pycache__"/script.stem/"internal"
        assert digest((managed/"RyuPy.Runtime.dll").read_bytes())==report["runtime_sha256"]
        rows=[json.loads(l) for l in receipts.read_text().splitlines()]
        assert any(x["kind"]=="module" and x["module"]=="lazy_imports" for x in rows)
        if not trial:
            assert status["exit"]==1 and not stdout and GUARD.encode() in stderr and b'lazy_imports.py", line 82' in stderr
            return "guard-82"
        assert status["exit"]==0 and not stderr
        assert sum(x.get("qualname")=="DelayedImportErrorModule.__init__" for x in rows)==1
        assert sum(x.get("qualname")=="DelayedImportErrorModule.__getattr__" for x in rows)==2
        if stdout==expected[0]:
            return "matched"
        marker=b"private-observation True False\n"
        assert expected[0].endswith(marker)
        assert stdout==expected[0][:-len(marker)]+b"private-observation False True\n"
        print("::warning::Private instance storage differs from CPython. Not semantic parity.")
        return "private-storage-mismatch"



UUID_FLAG="RYUPY_TEST_UUID_VALUES"
assert UUID_FLAG not in os.environ and UUID_FLAG not in env
MISSING=b"ModuleNotFoundError: No module named 'uuid'"
# Genuine previous product (layout only). OFF below is not that old binary:
# it has UUID compiled in but denies activation in the same process image.
report["previous_no_uuid"]={"run":49221993216,"job":151425512475,"artifact":16720808108,
    "artifact_sha256":"6edc5ee3f52c8b6e4da8b1701213434d6a3b962408ed314632149c8880c4bdc6",
    "runtime":"040198257565c3932c796995d9a3530e070d318c8e184f28fa980c9bf62fa312",
    "failure":"misc.py:16, no uuid"}
assert report["runtime_sha256"]!=report["previous_no_uuid"]["runtime"]
assert "native-uuid-values" in flags["ryupy_driver"]
assert b"PyUuid\x00" in (runtime/"RyuPy.Runtime.dll").read_bytes()

def provider_observation(target,evidence,exitcode,streams_ref):
    # Separate loader run, no CIL instrumentation. Keep the sole UUID activation.
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        binary=root/target.name
        shutil.copy2(target,binary)
        child={"HOME":folder,"TMPDIR":folder,"PATH":"","LC_ALL":"C.UTF-8",
               UUID_FLAG:"1","LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(root/"loader")}
        p=run_process([binary],root,child,evidence/"loaded",90,evidence,check=False)
        raw=b"".join(log.read_bytes() for log in root.glob("loader.*"))
        (evidence/"loader.log").write_bytes(raw)
        assert not p["failure"] and p["exit"]==exitcode and streams(evidence,"loaded")==streams_ref
        assert b"transferring control:" in raw and b"libc.so" in raw
        assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))

def uuid_case():
    # Reuse the exact upstream repository facts, two real schema methods and negatives.
    tools=runpy.run_path(str(ROOT/"tests/validation/uuid_values/gate.py"))
    source=tools["source"]()
    assert digest(source.encode())=="946a6a40fff20c8bece6a6949659029e298a45f348e127c4f1d949c9410eb9a7"
    evidence=OUT/"uuid"
    evidence.mkdir()
    with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory(prefix="UUID 移动 ") as moved:
        w=Path(td)
        main=w/"entry.py"
        main.write_text(source)
        run_process([sys.executable,"-ISB",main],w,env,evidence/"cp",60,evidence)
        cp=streams(evidence,"cp")
        assert not cp[1] and b"random format 128\n" in cp[0]
        assert digest(cp[0])=="171a03940b80d7966e441f478ff327b7df0ec34df8fe95649d6b052644409131"
        build=w/"build"
        run_process([cli,"--native","build",main,"--onefile","-o",build],w,env,evidence/"build",900,evidence)
        err=streams(evidence,"build")[1]
        witness=ilc_witness(build,err.decode(),main,evidence,digest(source.encode()))
        binary=verified_native(build,SimpleNamespace(name="entry"),err,mode="onefile")
        assert list(binary.parent.iterdir())==[binary]
        dist=build/"entry.dist"
        assert dist.is_dir() and not any(p.suffix.lower() in (".py",".pyc") or "python" in p.name.lower() for p in dist.rglob("*"))
        dest=Path(moved)
        target=dest/"entry"
        shutil.copy2(binary,target)
        sha=digest(target.read_bytes())
        shutil.rmtree(w)
        assert not w.exists() and list(dest.iterdir())==[target]
        child={"HOME":moved,"TMPDIR":moved,"PATH":"","LC_ALL":"C.UTF-8"}
        active=dict(child,**{UUID_FLAG:"1"})
        denied=run_process([target],dest,child,evidence/"off",60,evidence,check=False)
        out,err=streams(evidence,"off")
        assert not denied["failure"] and denied["exit"]==1 and not out and MISSING in err
        run_process([target,"--unsupported"],dest,active,evidence/"unsupported",60,evidence)
        assert streams(evidence,"unsupported")== (tools["NEGATIVE"],b"")
        run_process([target],dest,active,evidence/"on",60,evidence)
        assert streams(evidence,"on")==cp and digest(target.read_bytes())==sha
        provider_observation(target,evidence,0,cp)
        return dict(status="matched",source_sha256=digest(source.encode()),image=sha,ilc=witness,
                    lines=len(cp[0].splitlines()),stdout=digest(cp[0]),negative=digest(tools["NEGATIVE"]))

def deny_uuid(target,dest,clean,receipt,evidence,warm):
    assert UUID_FLAG not in clean and not receipt.exists()
    sha=digest(target.read_bytes())
    result=run_process([target],dest,clean,evidence/"off",90,evidence,check=False)
    actual=streams(evidence,"off")
    assert not result["failure"] and result["exit"]==1 and not actual[0]
    assert MISSING in actual[1] and b'misc.py", line 16' in actual[1]
    receipt.rename(evidence/"off.jsonl")
    rows=[json.loads(l) for l in (evidence/"off.jsonl").read_text().splitlines()]
    expected=["__main__"]+(["networkx_sample"] if warm else [])+[
        "networkx","networkx.lazy_imports","networkx.exception","networkx.utils","networkx.utils.misc"]
    assert [r["module"] for r in rows if r["kind"]=="module"]==expected
    assert not any(r["kind"]=="native-template" for r in rows)
    assert digest(target.read_bytes())==sha
    return dict(image=sha,modules=expected,exit=1,first="misc.py:16 uuid not activated")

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
            off=deny_uuid(target,dest,clean,receipt,evidence,warm)
            active=dict(clean,**{UUID_FLAG:"1"})
            assert set(active.items())-set(clean.items())=={(UUID_FLAG,"1")}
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
            if native["exit"]!=0 or cp!=actual:
                return dict(row,status="native-mismatch")
            want=[dict(kind="native-template",module=BANK["module"],function=fn,target=tgt)
                  for fn,tgt in (("argmap_shortest_path_1","argmap_shortest_path_2"),
                                 ("argmap_bidirectional_shortest_path_5","argmap_bidirectional_shortest_path_6"))]
            assert calls==want*(2 if warm else 1)
            return dict(row,status="matched-probed")

# A refusal is recorded as such. Neither a moved product nor a generic
# control receipt counts as proof that all original business bodies are CIL.
try:
    report["uuid"]=uuid_case()
except Exception as e:
    traceback.print_exc()
    report["uuid"]={"status":"invalid-evidence","detail":str(e)}
try:
    report["module_jit"]=module_case()
except Exception as e:
    traceback.print_exc()
    report["module_jit"]="unmatched: "+str(e)
try:
    report["generic"]=generic_gate()
except Exception as e:
    traceback.print_exc()
    report["generic"]="invalid: "+str(e)
save("summary.json",report)
for label in ("control","cold","warm"):
    try:
        row=execute(label)
    except Exception as e:
        traceback.print_exc()
        row=dict(status="invalid-evidence",detail=str(e))
    report["arms"][label]=row
    save("summary.json",report)
    print(label,json.dumps(row,ensure_ascii=False)[:1800],flush=True)
assert candidate_identity(ROOT)==identity
audit_sources(ROOT,store,[project])
control=report["arms"]["control"]
control_ok=(control["status"]=="unsupported" and
            {"networkx/utils/decorators.py:916:20","networkx/utils/decorators.py:917:9"}<=set(control["locations"]))
passed=control_ok and report["generic"]=="moved-generic-matched-and-both-rejections-verified"
passed &= report["uuid"]["status"]=="matched"
passed &= report["module_jit"] in (("matched","private-storage-mismatch") if trial else ("guard-82",))
for name in ("cold","warm"):
    row=report["arms"][name]
    if row["status"]!="matched-probed":
        print("::warning::No verified original NetworkX execution: "+name+" "+row["status"])
    passed &= row["status"]==("matched-probed" if trial else "guard-82")
report.update(complete=bool(passed),control_ok=control_ok,
              both_matched=all(report["arms"][k]["status"]=="matched-probed" for k in ("cold","warm")))
save("summary.json",report)
with open(os.environ.get("GITHUB_STEP_SUMMARY",OUT/"summary.md"),"a") as md:
    print("### "+variant+"; UUID facts: "+report["uuid"]["status"]+"; independent JIT: "+report["module_jit"].split(":")[0],file=md)
    print("|arm|status|first source site|thunk events|\n|---|---|---|---|",file=md)
    for k,v in report["arms"].items():
        print(f'|{k}|{v["status"]}|{next(iter(v.get("locations",[])),"-")}|{len(v.get("template_calls",[]))}|',file=md)
    print("\nA refusal is not a native pass. A bounded runtime thunk is not an application CIL function.",file=md)
sys.exit(0 if passed else 1)
