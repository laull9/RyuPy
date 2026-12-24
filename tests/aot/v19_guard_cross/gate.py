"""v18/v19 actual old source/descriptor/class gates; diagnostics separated from CP exact."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
TESTS=HERE.parents[1]
sys.path.insert(0,str(TESTS))
import run_projects_onefile as native
def call(i, name):
    return i["Op"] == "call" and name in str(i["Arg"])


def slot(ins, prefix="ldloc"):
    op = ins["Op"]
    if op.startswith(prefix + ".") and op[-1].isdigit():
        return int(op[-1])
    return ins["Arg"] if op in (prefix, prefix + ".s") else None


def audit(data):
    def find(name):
        return [(m, j) for m in data["Methods"] for j, i in enumerate(m["IL"]) if call(i, name)]

    reflected = find("PyOps::FinalizeReflectedOrdinaryClass[")
    ordinary = find("PyOps::FinalizeOrdinaryClass[")
    assert len(reflected) == len(ordinary) == 1, (reflected, ordinary)
    m, rf = reflected[0]
    m2, finish = ordinary[0]
    assert m is m2 and rf < finish
    il = m["IL"]
    reflected_owner = slot(il[rf - 1])
    owner = slot(il[finish - 1])
    assert reflected_owner is not None and owner is not None and owner != reflected_owner
    starts = [j for j, i in enumerate(il) if call(i, "PyOps::IterStart[")]
    imports = [j for j, i in enumerate(il) if call(i, "PyModules::Import[") and j > rf]
    guard = [j for j, i in enumerate(il) if call(i, "PyModuleInstances::ClassCellGuard[")]
    assert len(imports) == len(starts) == len(guard) == 1
    g = guard[0]
    assert rf < imports[0] < starts[0] < finish < g
    assert slot(il[g - 1]) == owner
    fields = [(j, i["Arg"]) for j, i in enumerate(il) if i["Op"] == "stsfld" and re.search(r"__mv\d+_Owner:", str(i["Arg"]))]
    assert len(fields) == 3 and len({arg for _, arg in fields}) == 1
    initialized, prior, pub = (j for j, _ in fields)
    assert initialized < prior < imports[0] < finish < g < pub
    assert il[initialized - 1]["Op"] == "ldnull"
    assert il[prior - 3]["Op"] == "ldstr" and il[prior - 3]["Arg"] == "old"
    assert slot(il[prior - 1]) == slot(il[prior - 2], "stloc")
    internal = [(j, i["Arg"]) for j, i in enumerate(il) if g < j < pub and i["Op"] == "stsfld" and "__class_" in str(i["Arg"]) and slot(il[j - 1]) == owner]
    assert len(internal) == 1 and all(i["Arg"] != internal[0][1] or i["Op"] != "stsfld" for i in il[:g])
    assert slot(il[pub - 1]) == owner or (il[pub - 1]["Op"] == "ldsfld" and il[pub - 1]["Arg"] == internal[0][1])
    field = fields[0][1]
    assert any(call(i,"PyErrors::LoadName[") and j>=2 and row["IL"][j-1]["Arg"]=="Owner" and row["IL"][j-2]["Op"]=="ldsfld" and row["IL"][j-2]["Arg"]==field for row in data["Methods"] for j,i in enumerate(row["IL"]))
    print("V15_ACTUAL_PHYSICAL", "reflected", il[rf]["Offset"], "reflected_owner", reflected_owner, "import", il[imports[0]]["Offset"], "iter", il[starts[0]]["Offset"], "ordinary_finish", il[finish]["Offset"], "guard", il[g]["Offset"], "internal", il[internal[0][0]]["Offset"], "public", il[pub]["Offset"], "owner", owner, flush=True)



def iscall(i,part):
    return i["Op"] in ("call","callvirt") and part in str(i["Arg"])
def calls(data,part):
    return [(m["Name"],j,i["Offset"]) for m in data["Methods"] for j,i in enumerate(m["IL"]) if iscall(i,part)]
def method(data,part):
    rows=[m for m in data["Methods"] if part in m["Name"]]
    assert len(rows)==1,(part,[m["Name"] for m in rows])
    return rows[0]
def physical(data,case,arm):
    cold=method(data,"::__init_functions[")
    il=cold["IL"]
    definitions={}; sources={}
    for m in data["Methods"]:
        code=m["IL"]
        for j,i in enumerate(code):
            if iscall(i,"PyTraceback::CreateCodeSource["):
                assert code[j+1]["Op"]=="stsfld"
                if code[j-1]["Op"]=="ldnull":
                    assert code[j-3]["Op"]==code[j-2]["Op"]=="ldstr"
                    sources[code[j+1]["Arg"]]=(code[j-3]["Arg"],code[j-1]["Op"])
    for j,i in enumerate(il):
        if iscall(i,"PyOps::FunctionDefinitionWithSource["):
            assert il[j-4]["Op"]=="ldsfld" and il[j-1]["Op"]=="ldsfld"
            definitions[il[j-4]["Arg"]]=(il[j-3]["Arg"],il[j-1]["Arg"],j)
    legacy={}; owned={}
    for j,i in enumerate(il):
        old=iscall(i,"PyOps::FunctionClosureLayout[")
        new=iscall(i,"PyOps::FunctionOwnedClosureLayout[")
        if not(old or new):continue
        fields=[k for k in range(j-1,-1,-1) if il[k]["Op"]=="ldsfld"]
        sig=il[fields[1 if new else 0]]["Arg"]
        q,source,at=definitions[sig]
        assert at<fields[1 if new else 0]<j
        layout=[x["Arg"] for x in il[fields[0]+1:j] if x["Op"]=="ldstr"]
        if new:
            assert il[fields[0]]["Arg"]==source
            assert sources[source]==("nested_origin","ldnull"),(q,source,sources)
        (owned if new else legacy)[sig]=(q,source,layout,i["Offset"])
    assert set(legacy).isdisjoint(owned)
    factory=calls(data,"PyModuleInstances::CreateOwnedFunctionWithClosureReceipt[")
    if case!="mixed" or arm=="v18":
        assert not(owned or factory),(case,arm,owned,factory)
    if case=="descriptor":
        assert any(q=="capture.<locals>.bind" and layout==["value"] for q,s,layout,o in legacy.values()),legacy
    if case=="mixed" and arm=="v19":
        assert {q:layout for q,s,layout,o in owned.values()}=={"outer":[],"outer.<locals>.inner":["x"]},owned
        assert len(factory)==2,factory
        assert any(q=="legacy_factory.<locals>.get" and layout==["x"] and s not in {s2 for q2,s2,l2,o2 in owned.values()} for q,s,layout,o in legacy.values()),legacy
        assert calls(data,"PyModules::RegisterInstanceSourceLocated["),sources
        named=calls(data,"PyModules::PrepareHardNamedFromList[")
        assert len(named)==1,named
        section=next(m["IL"] for m in data["Methods"] if m["Name"]==named[0][0])
        j=named[0][1]
        assert [x["Arg"] for x in section[j-30:j] if x["Op"]=="ldstr"][-3:]==["grove","origin","side"]
        keys=[section[k-1]["Arg"] for k in range(j+1,len(section)) if iscall(section[k],"PyModules::ReadHardNamedFromList[")]
        assert keys[:2]==["origin","side"],keys
        print("V19_NAMED_PE",named,keys,flush=True)
    print("V19_MARKERS",arm,case,"source",sources,"legacy",legacy,"owned",owned,"factory",factory,flush=True)

def read_pe(reader,pe,evidence,tag):
    assert pe.read_bytes()[:2]==b"MZ"
    data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
    (evidence/(tag+".json")).write_text(json.dumps(data,ensure_ascii=False))
    return data

def relative_pe(inspector,pe,case,arm,evidence,tag):
    p=subprocess.run(["dotnet",inspector,pe],capture_output=True)
    (evidence/(tag+".relative.stdout")).write_bytes(p.stdout);(evidence/(tag+".relative.stderr")).write_bytes(p.stderr)
    assert p.returncode==0 and not p.stderr,p
    lines=p.stdout.decode().splitlines()
    assert lines and all(x.startswith("RELATIVE ") for x in lines),(case,arm,lines)
    target="birch.reader" if case=="unproved" else "grove.reader"
    assert all(" "+target+" getter=" in x for x in lines),(case,arm,lines)
    print("V19_RELATIVE_REAL_PE",arm,case,tag,lines,flush=True)

def loader_after_move(evidence,expected):
    app=evidence.parent/"搬迁 product"/"entry"
    root=evidence.parent/"runtime"
    env={"PATH":"","HOME":str(root/"home"),"TMPDIR":str(root/"tmp"),"LC_ALL":"C.UTF-8","NO_COLOR":"1","PYTHONHOME":"/missing","PYTHONPATH":"/missing","DOTNET_ROOT":"/missing","LD_DEBUG":"files","LD_DEBUG_OUTPUT":str(evidence/"ld")}
    p=subprocess.run([app],cwd=root/"cwd",env=env,capture_output=True,timeout=120)
    assert (p.returncode,p.stdout,p.stderr)==expected,(p,expected)
    traces=[f.read_bytes().lower() for f in evidence.glob("ld.*")]
    assert sum(b"transferring control:" in x for x in traces)>=2 and not any(y in x for x in traces for y in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    assert not list((root/"tmp").iterdir())
    print("V19_MOVED_LOADER",len(traces),hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)

def main():
    old,new,cp39,proof,inspector=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    tool=proof/"tool";tool.mkdir(parents=True)
    for p in ("PeAudit.csproj","Program.cs"):shutil.copyfile(TESTS/"validation/foreach_pe_audit"/p,tool/p)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    results={}
    def test(arm,case):
        cli=old if arm=="v18" else new
        evidence=proof/arm/case/"evidence";evidence.mkdir(parents=True)
        expected_rt=(proof.parent/(("old" if arm=="v18" else "new")+".sha256")).read_text().split()[0]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"entry.py"
            if case in ("context","unproved","mixed"):
                f=TESTS/"fixtures"/("native_default_relative_"+("context" if case=="mixed" else case))
                shutil.copytree(f,root,dirs_exist_ok=True)
                if case=="mixed":
                    src.write_bytes(src.read_bytes()+(HERE/"mixed_suffix.py").read_bytes())
                    shutil.copyfile(HERE/"nested_origin.py",root/"nested_origin.py")
            elif case=="class":
                shutil.copyfile(HERE/"combined.py",src)
            elif case=="descriptor":
                shutil.copyfile(TESTS/"cases/function_definition/function_get_capture/entry.py",src)
            frozen={str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(root.rglob("*.py"))}
            print("V19_SOURCE",arm,case,frozen,flush=True)
            cp=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(p.returncode==0 and not p.stderr for p in cp) and cp[0].stdout==cp[1].stdout,(case,cp)
            target=(0,cp[0].stdout,b"")
            for tag,p in zip(("cp312","cp39"),cp):(evidence/(tag+".stdout")).write_bytes(p.stdout)
            print("V19_CP",arm,case,repr(target),flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(arm,case,tag,row)
                print("V19_REAL",arm,case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            actual=run("default",[cli,"run",src])
            for pic in ("0","1"):
                assert run("pic"+pic,[cli,"--native","run",src],dict(env,RYUPY_PIC=pic))==actual
            if case=="unproved":
                assert target==(0,b"ModuleNotFoundError\n",b"") and actual==(0,b"NotImplementedError\n",b"")
            elif case=="mixed":
                assert target[1].endswith(b"nested descriptor True\n"),target
                if arm=="v19":
                    assert actual==(0,target[1].removesuffix(b"True\n")+b"AttributeError\n",b""),(arm,case,target,actual)
            else:
                assert actual==target,(arm,case,target,actual)
            build=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
            if build[0]:
                assert arm=="v18" and case=="mixed" and build[0]==1 and b"[E0100]" in build[2],build
                b,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and b["status"]=="unsupported" and not list((root/"out").rglob("*.dll")),b
                print("V19_OLD_MIX_COMPILE_BOUNDARY",actual,build,b,flush=True)
                results[arm,case]=actual
                return
            pe=root/"PE/internal/entry.dll"
            assert run("pe",["dotnet",pe])==actual
            data=read_pe(reader,pe,evidence,"physical")
            physical(data,case,arm)
            if case=="class":audit(data)
            if case in ("context","unproved","mixed"):relative_pe(inspector,pe,case,arm,evidence,"physical")
            b,exe=native.build(cli,src,[],root/"out",evidence,env)
            if exe is None:
                assert arm=="v18" and case=="mixed" and b["status"]=="unsupported" and not list((root/"out").rglob("*.dll")),b
                print("V19_OLD_MIX_AOT_BOUNDARY",actual,b,flush=True)
                results[arm,case]=actual
                return
            attempt,=(root/"out/entry.build").glob("attempt-*")
            aot=attempt/"entry.dll"
            assert aot.is_file(),list(attempt.iterdir())
            assert hashlib.sha256((attempt/"RyuPy.Runtime.dll").read_bytes()).hexdigest()==expected_rt
            rsp,=attempt.rglob("*.ilc.rsp")
            for key in ("entry.dll","RyuPy.Runtime.dll"):
                assert key in rsp.read_text(encoding="utf-8-sig"),(key,rsp)
            data=read_pe(reader,aot,evidence,"physical-aot")
            physical(data,case,arm)
            if case=="class":audit(data)
            if case in ("context","unproved","mixed"):relative_pe(inspector,aot,case,arm,evidence,"physical-aot")
            if case=="mixed" and arm=="v19":
                manifest=json.loads((root/"out/entry.dist/ryupy-artifact.json").read_bytes())
                modules={m["name"]:m for m in manifest["modules"]}
                n=modules["nested_origin"]
                assert n["environment_reason"]=="ordinary-nested-direct-globals" and n["getter"] is None and n["setter"] is None
                for p in ("grove","grove.reader","grove.side","marsh","marsh.side"):
                    assert modules[p]["environment_reason"]!="ordinary-nested-direct-globals",modules[p]
                print("V19_REAL_MODULE_ORIGINS",{m:(r["environment_reason"],r["getter"] is None) for m,r in modules.items()},flush=True)
            assert all(hashlib.sha256((root/name).read_bytes()).hexdigest()==sha for name,sha in frozen.items()), "physical source changed"
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==actual,(case,arm,row,streams,actual)
            loader_after_move(evidence,actual)
            print("V19_ACTUAL_MOVED",arm,case,"cp_equal",actual==target,"observed",repr(actual),flush=True)
            results[arm,case]=actual
    failures=[]
    for case in ("context","unproved","class","descriptor","mixed"):
        for arm in ("v18","v19"):
            try:test(arm,case)
            except Exception:
                traceback.print_exc()
                failures.append((arm,case))
    print("V19_CROSS_FAILURES",failures,flush=True)
    assert not failures
    assert all(results["v18",c]==results["v19",c] for c in ("context","unproved","class","descriptor"))
if __name__=="__main__":main()
