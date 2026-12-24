"""v19 bounded refusal: real old positive cases plus exact previous wrong mixed sources."""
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
        assert not named,named
        assert not calls(data,"PyModules::PrepareHardRelativeFromList[")
        assert not calls(data,"PyModules::SealHardNamedSource[")
        fallback=[(m["Name"],i["Offset"],m["IL"][j-2:j]) for m in data["Methods"] for j,i in enumerate(m["IL"]) if iscall(i,"PyModules::ImportAttr[")]
        print("V19_RED_MIX_FALLBACK",fallback,flush=True)
        assert any("grove.side" in str(x) for x in fallback),fallback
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

def provenance(data,case,tag):
    cold=method(data,"::__init_functions[")["IL"]
    regs={}
    for j,i in enumerate(cold):
        arg=str(i["Arg"])
        if not iscall(i,"PyModules::Register"):continue
        if any(s in arg for s in ("RegisterSourceLocated[","RegisterRetryAwareSourceLocated[")):
            k=j-16
            assert cold[k]["Op"]=="ldstr"
            regs[cold[k]["Arg"]]=("legacy",cold[k:k+4])
        elif "RegisterInstanceSourceLocated[" in arg:
            k=j-9
            assert cold[k]["Op"]=="ldstr"
            regs[cold[k]["Arg"]]=("instance",cold[k:k+4])
    print("V19_RED_REGISTRY",case,tag,regs,flush=True)
    if case=="mixed":
        assert regs["nested_origin"][0]=="instance"
        for m in ("grove","grove.reader","grove.side","marsh","marsh.side"):
            assert regs[m][0]=="legacy"
        assert not calls(data,"PyModules::SealHardNamedSource[")
        assert not calls(data,"PyModules::PrepareHardRelativeFromList[")
        assert not calls(data,"PyModules::PrepareHardNamedFromList[")
        physical(data,case,"v19")
    else:
        named=calls(data,"PyModules::PrepareHardNamedFromList[")
        seals=calls(data,"PyModules::SealHardNamedSource[")
        print("V19_RED_OTHER_SITE",case,tag,named,seals,flush=True)
        if case=="named_pure":assert named and seals
        else:assert not(named or seals)
        if case in ("safe","raw"):
            assert regs["nested_origin"][0]=="instance"
            assert all(regs[m][0]=="legacy" for m in ("lake","lake.child"))
            assert len(calls(data,"PyOps::FunctionOwnedClosureLayout["))==len(calls(data,"PyModuleInstances::CreateOwnedFunctionWithClosureReceipt["))==2

def main():
    cli,cp39,proof,rt,inspector=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    expected_rt=hashlib.sha256(rt.read_bytes()).hexdigest()
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    tool=proof/"tool";tool.mkdir(parents=True)
    for p in ("PeAudit.csproj","Program.cs"):shutil.copyfile(TESTS/"validation/foreach_pe_audit"/p,tool/p)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    blocked={"mixed","relative_mixed","named_mixed"}
    message="普通嵌套 globals 与已认证具名/相对导入的同图执行尚未证明".encode()
    def test(case):
        evidence=proof/case/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"entry.py"
            if case in ("context","unproved","mixed","relative_mixed"):
                target="unproved" if case=="unproved" else "context"
                shutil.copytree(TESTS/("fixtures/native_default_relative_"+target),root,dirs_exist_ok=True)
                if case in ("mixed","relative_mixed"):
                    add=(HERE/"mixed_suffix.py").read_bytes() if case=="mixed" else b"import nested_origin\nprint('nested',nested_origin.callback())\n"
                    src.write_bytes(src.read_bytes()+add)
                    shutil.copyfile(HERE/"nested_origin.py",root/"nested_origin.py")
            elif case=="class":shutil.copyfile(HERE/"combined.py",src)
            elif case=="descriptor":shutil.copyfile(TESTS/"cases/function_definition/function_get_capture/entry.py",src)
            else:
                (root/"lake").mkdir()
                (root/"lake/__init__.py").write_text("first='old'\n")
                (root/"lake/child.py").write_text("import lake\nlake.first='new'\nx=5\n"+("y=6\n" if case=="raw" else ""))
                if case=="safe":src.write_text("import lake.child as child\nimport nested_origin\nprint('safe',child.x,nested_origin.callback())\n")
                elif case=="raw":src.write_text("from lake.child import x,y\nimport nested_origin\nprint('raw',x,y,nested_origin.callback())\n")
                else:src.write_text("from lake import first,child\nprint('named',first,child.x)\n"+("import nested_origin\nprint('nested',nested_origin.callback())\n" if case=="named_mixed" else ""))
                if case!="named_pure":shutil.copyfile(HERE/"nested_origin.py",root/"nested_origin.py")
            frozen={str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(root.rglob("*.py"))}
            locked={"mixed":"1a4f936382ac985bdfde059d066c0d281552fb4152c016f333f682aac3f0ba4b","safe":"b9dbdc29efcd0dd0ff0e72e3d171f9f383e29f6915349a4452835d88f0ecc1cc","named_pure":"ef4b17226f7bfcf10e8ec9a6814bce4766d574e79a3e77a855e7727f192acc0a","named_mixed":"2aa09a85882e60a4cb78bdd1f5cee5b6894c9e056988981815d19d02e054d912"}
            if case in locked:assert frozen["entry.py"]==locked[case],(case,frozen)
            print("V19_GUARD_SOURCE",case,frozen,flush=True)
            cp=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(p.returncode==0 and not p.stderr for p in cp) and cp[0].stdout==cp[1].stdout,(case,cp)
            target=(0,cp[0].stdout,b"")
            for tag,p in zip(("cp312","cp39"),cp):(evidence/(tag+".stdout")).write_bytes(p.stdout)
            print("V19_GUARD_CP",case,repr(target),flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                result=(row["exit"],out,err)
                print("V19_GUARD_REAL",case,tag,repr(result),flush=True)
                return result
            def denial(value):
                code,out,err=value
                assert code==1 and not out and b"[E0100] Error: "+message in err,(case,value)
                path=b"grove/reader.py:" if case=="relative_mixed" else b"entry.py:"
                assert path in err and b"from " in err,(case,value)
                return err.splitlines()[0]
            observations=[run("default",[cli,"run",src])]
            for pic in ("0","1"):observations.append(run("pic"+pic,[cli,"--native","run",src],dict(env,RYUPY_PIC=pic)))
            if case in blocked:
                normalized=[denial(x) for x in observations]
                normalized.append(denial(run("pemade",[cli,"--native","build",src,"-o",root/"PE"])))
                b,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and b["status"]=="unsupported" and message.decode() in b["detail"],(case,b)
                assert not list(root.rglob("*.dll")) and not list(root.rglob("*.ilc.rsp")) and not any(p.is_file() for directory in root.rglob("entry.onefile") for p in directory.rglob("*")),case
                assert len(set(normalized))==1
                print("V19_GUARD_REJECTED_NO_PRODUCT",case,repr(target),b,flush=True)
                return
            actual=observations[0]
            assert all(x==actual for x in observations)
            if case=="unproved":
                assert target==(0,b"ModuleNotFoundError\n",b"") and actual==(0,b"NotImplementedError\n",b"")
            else:assert actual==target,(case,target,actual)
            assert run("pemade",[cli,"--native","build",src,"-o",root/"PE"])[0]==0
            pe=root/"PE/internal/entry.dll"
            assert run("pe",["dotnet",pe])==actual
            def inspect(pe,tag):
                data=read_pe(reader,pe,evidence,tag)
                if case in ("safe","raw","named_pure"):provenance(data,case,tag)
                else:physical(data,case,"v19")
                if case=="class":audit(data)
                if case in ("context","unproved"):relative_pe(inspector,pe,case,"guard",evidence,tag)
            inspect(pe,"physical")
            b,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,b
            attempt,=(root/"out/entry.build").glob("attempt-*")
            assert hashlib.sha256((attempt/"RyuPy.Runtime.dll").read_bytes()).hexdigest()==expected_rt
            rsp,=attempt.rglob("*.ilc.rsp")
            for key in ("entry.dll","RyuPy.Runtime.dll"):assert key in rsp.read_text(encoding="utf-8-sig")
            inspect(attempt/"entry.dll","physical-aot")
            manifest=(root/"out/entry.dist/ryupy-artifact.json").read_bytes()
            (evidence/"manifest.json").write_bytes(manifest)
            rows=json.loads(manifest)
            if case in ("safe","raw"):
                origin,=[m for m in rows["modules"] if m["name"]=="nested_origin"]
                assert origin["environment_reason"]=="ordinary-nested-direct-globals" and origin["getter"] is None and origin["setter"] is None
                assert rows.get("default_source_plan") is None
                assert {(m["module_name"]) for m in rows["module_locations"]}=={m["name"] for m in rows["modules"]}
            if case=="named_pure":
                assert rows["default_source_plan"]["mode"]=="closed_hard_package_families"
                assert rows["default_source_plan"]["automatic_instance_modules"]==[]
            print("V19_GUARD_MANIFEST",case,rows.get("default_source_plan"),[(m["name"],m["environment_reason"],m["getter"] is None) for m in rows["modules"]],flush=True)
            assert all(hashlib.sha256((root/name).read_bytes()).hexdigest()==sha for name,sha in frozen.items())
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==actual,(row,streams,actual)
            loader_after_move(evidence,actual)
            print("V19_GUARD_MOVED",case,"cp_equal",actual==target,repr(actual),flush=True)
    failures=[]
    for case in ("mixed","relative_mixed","named_mixed","safe","raw","named_pure","context","unproved","class","descriptor"):
        try:test(case)
        except Exception:traceback.print_exc();failures.append(case)
    print("V19_GUARD_FAILURES",failures,flush=True)
    assert not failures
if __name__=="__main__":main()
