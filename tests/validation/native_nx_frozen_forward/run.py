"""NX full-package original package: bounded forwarding trial. Outside repo. -ISB CPython 3.12.13 Linux x64."""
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
report=dict(head=rev,flags=flags,cli_sha256=digest(cli.read_bytes()),
            runtime_sha256=digest((runtime/"RyuPy.Runtime.dll").read_bytes()),complete=False,
            label="instrumented NativeAOT; bounded template is not user CIL",arms={})
save("summary.json",report)
env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","RYUPY_RUNTIME_DIR",
        "MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
generic=ROOT/"tests/aot/frozen_forward"
loader=runpy.run_path(str(ROOT/"tests/aot/ordinary_mi/view_gate.py"))["verify_clean_loader"]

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
            native=run_process([target],dest,clean,evidence/"native",90,evidence,check=False)
            actual=streams(evidence,"native")
            events=[json.loads(l) for l in receipt.read_text().splitlines()] if receipt.exists() else []
            calls=[e for e in events if e["kind"]=="native-template"]
            row=dict(phase="moved-execution",exit=native["exit"],failure=native["failure"],
                     first_error=actual[1].decode(errors="replace")[:1500],template_calls=calls,
                     event_count=len(events),last_events=events[-6:],sha256=digest(target.read_bytes()))
            if native["failure"] or native["exit"]!=0 or cp!=actual:
                return dict(row,status="native-mismatch")
            want=[dict(kind="native-template",module=BANK["module"],function=fn,target=tgt)
                  for fn,tgt in (("argmap_shortest_path_1","argmap_shortest_path_2"),
                                 ("argmap_bidirectional_shortest_path_5","argmap_bidirectional_shortest_path_6"))]
            assert calls==want*(2 if warm else 1)
            (evidence/"loader.log").write_bytes(loader(target,cp))
            return dict(row,status="matched-probed",loader="no Python provider load observed")

# A refusal is recorded as such. Neither a moved product nor a generic
# control receipt counts as proof that all original business bodies are CIL.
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
for name in ("cold","warm"):
    row=report["arms"][name]
    if row["status"]!="matched-probed":
        print("::warning::No verified original NetworkX execution: "+name+" "+row["status"])
        passed &= row["status"]=="unsupported" and (row.get("detail") or "").startswith("[E0100] Error:")
report.update(complete=bool(passed),control_ok=control_ok,
              both_matched=all(report["arms"][k]["status"]=="matched-probed" for k in ("cold","warm")))
save("summary.json",report)
with open(os.environ.get("GITHUB_STEP_SUMMARY",OUT/"summary.md"),"a") as md:
    print("### NetworkX frozen-forward observations; no default promotion",file=md)
    print("|arm|status|first source site|thunk events|\n|---|---|---|---|",file=md)
    for k,v in report["arms"].items():
        print(f'|{k}|{v["status"]}|{next(iter(v.get("locations",[])),"-")}|{len(v.get("template_calls",[]))}|',file=md)
    print("\nA refusal is not a native pass. A bounded runtime thunk is not an application CIL function.",file=md)
sys.exit(0 if passed else 1)
