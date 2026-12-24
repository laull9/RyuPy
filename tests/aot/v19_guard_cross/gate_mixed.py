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
def physical(data,case,has_nested):
    cold=method(data,"::__init_functions[")["IL"]
    definitions={};instance_sources={};legacy={};owned={}
    for m in data["Methods"]:
        il=m["IL"]
        for j,i in enumerate(il):
            if iscall(i,"PyTraceback::CreateCodeSource[") and il[j-1]["Op"]=="ldnull":
                assert il[j-3]["Op"]==il[j-2]["Op"]=="ldstr" and il[j+1]["Op"]=="stsfld"
                instance_sources[il[j+1]["Arg"]]=il[j-3]["Arg"]
    for j,i in enumerate(cold):
        if iscall(i,"PyOps::FunctionDefinitionWithSource["):
            assert cold[j-4]["Op"]=="ldsfld" and cold[j-1]["Op"]=="ldsfld"
            definitions[cold[j-4]["Arg"]]=(cold[j-3]["Arg"],cold[j-1]["Arg"],j)
    for j,i in enumerate(cold):
        old=iscall(i,"PyOps::FunctionClosureLayout[");new=iscall(i,"PyOps::FunctionOwnedClosureLayout[")
        if not(old or new):continue
        fields=[k for k in range(j-1,-1,-1) if cold[k]["Op"]=="ldsfld"]
        sig=cold[fields[1 if new else 0]]["Arg"]
        q,source,at=definitions[sig]
        assert at<fields[1 if new else 0]<j
        layout=[x["Arg"] for x in cold[fields[0]+1:j] if x["Op"]=="ldstr"]
        if new:assert cold[fields[0]]["Arg"]==source and instance_sources[source]=="nested_origin"
        (owned if new else legacy)[sig]=(q,source,layout,i["Offset"])
    assert set(legacy).isdisjoint(owned)
    factory=calls(data,"PyModuleInstances::CreateOwnedFunctionWithClosureReceipt[")
    if has_nested:
        assert {q:layout for q,s,layout,o in owned.values()}=={"outer":[],"outer.<locals>.inner":["x"]},owned
        assert len(factory)==2,factory
    else:assert not(owned or factory),(case,owned,factory)
    if case=="mixed":assert any(q=="legacy_factory.<locals>.get" and layout==["x"] and s not in instance_sources for q,s,layout,o in legacy.values()),legacy
    if case=="descriptor":assert any(q=="capture.<locals>.bind" and layout==["value"] for q,s,layout,o in legacy.values()),legacy
    print("MIX_HARD_MARKERS",case,legacy,owned,factory,flush=True)

def registration(data):
    cold=method(data,"::__init_functions[")["IL"]
    regs={}; seals={}; payload=None
    for j,i in enumerate(cold):
        arg=str(i["Arg"])
        if not i["Op"]=="call":continue
        if any(x in arg for x in ("PyModules::RegisterSourceLocated[","PyModules::RegisterRetryAwareSourceLocated[","PyModules::RegisterCallableRetrySourceLocated[")):
            k=j-16
            assert cold[k]["Op"]=="ldstr" and cold[k+3]["Op"]=="ldc.i8" and cold[k+4]["Op"]=="ldstr"
            a,b,c=[cold[k+8+3*i] for i in range(3)]
            assert all(x["Op"]=="ldftn" for x in (a,b,c))
            regs[cold[k]["Arg"]]={"mode":"legacy","kind":int(cold[k+3]["Arg"]),"path":cold[k+4]["Arg"],"init":a["Arg"],"get":b["Arg"],"set":c["Arg"]}
        elif "PyModules::RegisterInstanceSourceLocated[" in arg:
            k=j-9
            assert cold[k]["Op"]=="ldstr" and cold[k+3]["Op"]=="ldc.i8" and cold[k+4]["Op"]=="ldstr"
            assert cold[k+7]["Op"]=="ldftn"
            regs[cold[k]["Arg"]]={"mode":"instance","kind":int(cold[k+3]["Arg"]),"path":cold[k+4]["Arg"],"init":cold[k+7]["Arg"]}
        elif "PyModules::SealHardNamedSource[" in arg:
            assert cold[j-4]["Op"]=="ldstr" and cold[j-3]["Op"]=="ldnull" and cold[j-2]["Op"]=="ldftn"
            name=cold[j-4]["Arg"];assert name not in seals
            assert regs[name]["mode"]=="legacy" and cold[j-2]["Arg"]==regs[name]["init"]
            seals[name]=cold[j-2]["Arg"]
        elif "PyModules::ConfigureOptionalSources[" in arg:
            assert payload is None and cold[j-1]["Op"]=="ldstr"
            payload=cold[j-1]["Arg"]
        else:
            assert "PyModules::RegisterCandidate" not in arg
    return regs,seals,payload

def verify_named_receipt(data,case,tag,named,regs,seals):
    # 原实际 PE：Prepare 接收 owner + 两个完整数组（成员、有证明的负项）。
    # 负项再次含第一个成员，不能按附近任意 ldstr 的窗口冒充参数。
    assert len(named)==1,named
    name,j,offset=named[0]
    assert name=="RyuPy.Generated.Module::m0___module_main[0;0;0]()->Void",named
    m=next(m for m in data["Methods"] if m["Name"]==name);il=m["IL"]
    owner,keys,absent=("grove",("origin","side"),("origin",)) if case=="mixed" else ("lake",("first","child"),("first",))
    obj="[System.Runtime]System.Object"
    prepare="[RyuPy.Runtime]RyuPy.Runtime.PyModules::PrepareHardNamedFromList[0;0;3](String,Object[],Object[])->Object"
    read="[RyuPy.Runtime]RyuPy.Runtime.PyModules::ReadHardNamedFromList[0;0;2](Object,String)->Object"
    assert owner in seals and owner+"."+keys[1] in seals and owner+"."+absent[0] not in regs
    assert regs[owner]["mode"]==regs[owner+"."+keys[1]]["mode"]=="legacy"
    assert seals[owner]==regs[owner]["init"] and seals[owner+"."+keys[1]]==regs[owner+"."+keys[1]]["init"]
    def expect(at,op,arg=None):
        assert il[at]["Op"]==op and il[at]["Arg"]==arg,(case,tag,at,il[at],op,arg)
    def i4(at,value):
        ins=il[at]
        assert (ins["Op"],ins["Arg"]) in ((f"ldc.i4.{value}",None),("ldc.i4.s",value),("ldc.i4",value)),(case,tag,at,ins,value)
    def array(at,values):
        i4(at,len(values));expect(at+1,"newarr",obj);at+=2
        for k,value in enumerate(values):
            expect(at,"dup");i4(at+1,k);expect(at+2,"ldstr",value);expect(at+3,"stelem",obj);at+=4
        return at
    at=j-(1+2+4*len(keys)+2+4*len(absent))
    start=at;expect(at,"ldstr",owner);at+=1
    at=array(at,keys);at=array(at,absent)
    assert at==j and il[j]["Offset"]==offset
    expect(j,"call",prepare);assert il[j]["CallArgs"]==3 and il[j]["CallReturns"] is True
    receipt=slot(il[j+1],"stloc");assert receipt is not None
    at=j+2;writes=[];reads=[];temporaries=set()
    for key in keys:
        assert slot(il[at])==receipt,(case,tag,receipt,il[at])
        expect(at+1,"ldstr",key);expect(at+2,"call",read)
        assert il[at+2]["CallArgs"]==2 and il[at+2]["CallReturns"] is True
        temp=slot(il[at+3],"stloc")
        assert temp is not None and temp!=receipt and temp not in temporaries
        temporaries.add(temp);assert slot(il[at+4])==temp
        dest=il[at+5]
        assert dest["Op"]=="stsfld" and re.fullmatch(r"RyuPy\.Generated\.Module::m0___mv\d+_"+re.escape(key)+r":\[System\.Runtime\]System\.Object",dest["Arg"]),dest
        reads.append(il[at+2]["Offset"]);writes.append((dest["Arg"],dest["Offset"]));at+=6
    assert len({p for p,_ in writes})==len(keys)
    assert calls({"Methods":[m]},"PyModules::ReadHardNamedFromList[")==[(name,j+4,reads[0]),(name,j+10,reads[1])]
    for (field,_),key in zip(writes,keys):
        assert any(il[k]["Op"]=="ldsfld" and il[k]["Arg"]==field
                   and il[k+1]["Op"]=="ldstr" and il[k+1]["Arg"]==key
                   and iscall(il[k+2],"PyErrors::LoadName[")
                   for k in range(at,len(il)-2)),(case,tag,key,field)
    print("MIX_HARD_NAMED_EXACT_RECEIPT",case,tag,owner,keys,absent,
          "prepare",offset,"receipt_local",receipt,"reads",reads,"stores",writes,
          "actual_array_ops",[(x["Offset"],x["Op"],x["Arg"]) for x in il[start:j+1]],flush=True)

def authority(data,case,actual,tag,manifest=None):
    regs,seals,payload=registration(data)
    nested="nested_origin" in regs
    physical(data,case,nested)
    print("MIX_HARD_ACTUAL_REGISTRY",case,tag,regs,"seals",seals,flush=True)
    if nested:
        assert regs["nested_origin"]["mode"]=="instance" and all(r["mode"]=="legacy" for n,r in regs.items() if n!="nested_origin")
        assert "nested_origin" not in seals
    expected_family={
        "mixed":{"grove","grove.reader","grove.side","marsh","marsh.side"},
        "relative_mixed":{"grove","grove.reader","grove.side","marsh","marsh.side"},
        "named_mixed":{"lake","lake.child"},
        "typed_c3":{"lake","lake.child"},
        "unproved_mixed":{"birch","birch.reader","birch.item"},
        "named_pure":{"lake","lake.child"},
        "context":{"grove","grove.reader","grove.side","marsh","marsh.side"},
        "unproved":{"birch","birch.reader","birch.item"}
    }.get(case,set())
    assert set(seals)==expected_family,(case,seals,expected_family)
    named=calls(data,"PyModules::PrepareHardNamedFromList[")
    if case in ('mixed','named_mixed','named_pure','typed_c3'):
        verify_named_receipt(data,case,tag,named,regs,seals)
    else:assert not named,named
    if tag=="jit":assert payload is None and all(r["kind"]==1 for r in regs.values()),(case,regs,payload)
    elif expected_family:
        assert payload is not None
        wire=json.loads(payload)
        assert wire["schema_version"]==3 and set(wire["locations"])==expected_family,(case,wire,expected_family)
        assert not any(wire[k] for k in ("roots","dependencies","deferred","outside","closed_unplanned","external_dependencies"))
        for n,val in wire["locations"].items():
            assert regs[n]["mode"]=="legacy" and regs[n]["kind"]==val["kind"]==2 and regs[n]["path"]==val["path"] and val["registration"]=="active", (n,val,regs[n])
        p=manifest["default_source_plan"]
        if nested:
            assert p["schema_version"]==2 and p["mode"]=="independent_hard_family_authority_and_instance_locations"
            assert p["candidate_payload_sha256"]==hashlib.sha256(payload.encode()).hexdigest()
            assert p["hard_authority_modules"]==sorted(expected_family) and p["automatic_instance_modules"]==["nested_origin"] and p["deferred_sources"]==[]
            assert not wire["protected"]
            assert manifest["compiler"]["options"]["experimental_mixed_hard_families"] is True
            assert manifest["scope"]["automatic_module_locations_complete"] is True
            locs={m["module_name"]:m["relative_file"] for m in manifest["module_locations"]}
            assert set(locs)==set(regs)
            assert all(regs[n]["kind"]==2 and regs[n]["path"]==p for n,p in locs.items())
            assert set(wire["locations"]).isdisjoint(p["automatic_instance_modules"])
            mod={m["name"]:m for m in manifest["modules"]}
            assert mod["nested_origin"]["getter"] is None and mod["nested_origin"]["setter"] is None and mod["nested_origin"]["environment_reason"]=="ordinary-nested-direct-globals"
            assert all(mod[n]["getter"] is not None and mod[n]["setter"] is not None for n in expected_family)
        else:
            assert p["mode"]=="closed_hard_package_families" and p["automatic_instance_modules"]==[]
        print("MIX_HARD_ACTUAL_AUTHORITY",case,tag,wire,p,flush=True)
    else:
        assert payload is None and manifest.get("default_source_plan") is None,(case,payload)
    if case in ("mixed","relative_mixed","unproved_mixed","context","unproved"):
        rel=calls(data,"PyModules::PrepareHardRelativeFromList[")
        assert rel,(case,tag,rel)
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

def build_native(cli,entry,root,evidence,env,enable):
    if not enable:return native.build(cli,entry,[],root,evidence,env)
    cmd=[cli,"--native","--experimental-mixed-hard-families","build",entry,"--onefile","-o",root]
    row=native.run_process(cmd,root.parent,env,evidence/"build",360,evidence,check=False)
    err=native.streams(evidence,"build")[1]
    status,diagnostic=native.build_status(row,err)
    if status!="built":return {"status":status,"detail":diagnostic,"build_exit":row["exit"]},None
    from types import SimpleNamespace
    binary=native.verified_native(root,SimpleNamespace(name=entry.stem),err,mode="onefile")
    assert binary.relative_to(root)==Path(entry.stem+".onefile")/entry.stem
    assert {p.name for p in binary.parent.iterdir()}=={binary.name}
    dist=root/(entry.stem+".dist")
    assert dist.is_dir() and not [p for p in dist.rglob("*") if p.name=="cpython-provider.json" or p.name.startswith("libpython")]
    return {"status":"built","archive_bytes":binary.stat().st_size},binary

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
    original_block="普通嵌套 globals 与已认证具名/相对导入的同图执行尚未证明".encode()
    experimental_block="混合硬源实验".encode()
    negative={"hardlink","symlink","instance_caller","unknown","c3_conflict"}
    def source_files(root,case):
        src=root/"entry.py"
        if case in ("context","unproved","mixed","relative_mixed","unproved_mixed","unknown"):
            target="unproved" if case in ("unproved","unproved_mixed") else "context"
            shutil.copytree(TESTS/("fixtures/native_default_relative_"+target),root,dirs_exist_ok=True)
            if case in ("mixed","relative_mixed","unproved_mixed","unknown"):
                add=(HERE/"mixed_suffix.py").read_bytes() if case=="mixed" else b"import nested_origin\nprint('nested',nested_origin.callback())\n"
                src.write_bytes(src.read_bytes()+add)
                shutil.copyfile(HERE/"nested_origin.py",root/"nested_origin.py")
            if case=="unknown":
                r=root/"grove/reader.py"
                r.write_bytes(r.read_bytes()+b"\ndef missing():\n    from .not_present import value,other\n    return value\n")
                src.write_bytes(src.read_bytes()+b"try:\n    r.missing()\nexcept ImportError as e:\n    print(type(e).__name__)\n")
        elif case=="class":shutil.copyfile(HERE/"combined.py",src)
        elif case=="descriptor":shutil.copyfile(TESTS/"cases/function_definition/function_get_capture/entry.py",src)
        elif case=="c3_conflict":
            files={
                "source.py":"class First: pass\nclass Another: pass\n",
                "bundle/__init__.py":"from bundle.defs import Root as Public\n",
                "bundle/defs.py":"from source import First as Root\n",
                "bundle/data.py":"x=1\ny=2\n",
                "bundle/reader.py":"def read():\n    from .data import x,y\n    return x+y\n",
                "receiver.py":"from bundle import Public as Pick\n",
                "alias.py":"from receiver import Pick\n",
                "leaf.py":"from alias import Pick\nfrom source import Another\nclass Child(Pick,Another): pass\n",
                "entry.py":"import nested_origin\nimport bundle.reader as r\nfrom leaf import Child\nprint(r.read(),Child.__name__,nested_origin.callback())\n"
            }
            for p,t in files.items():
                path=root/p;path.parent.mkdir(exist_ok=True,parents=True);path.write_text(t)
            shutil.copyfile(HERE/"nested_origin.py",root/"nested_origin.py")
        else:
            (root/"lake").mkdir()
            (root/"lake/__init__.py").write_text("first='old'\n")
            (root/"lake/child.py").write_text("import lake\nlake.first='new'\nx=5\n"+("y=6\n" if case=="raw" else ""))
            if case=="safe":src.write_text("import lake.child as child\nimport nested_origin\nprint('safe',child.x,nested_origin.callback())\n")
            elif case=="raw":src.write_text("from lake.child import x,y\nimport nested_origin\nprint('raw',x,y,nested_origin.callback())\n")
            else:src.write_text("from lake import first,child\nprint('named',first,child.x)\n"+("import nested_origin\nprint('nested',nested_origin.callback())\n" if case!="named_pure" else ""))
            if case!="named_pure":shutil.copyfile(HERE/"nested_origin.py",root/"nested_origin.py")
            if case=="hardlink":os.link(root/"lake/child.py",root/"alias.py")
            if case=="symlink":
                (root/"lake/child.py").rename(root/"backing.py");(root/"lake/child.py").symlink_to(root/"backing.py")
            if case=="instance_caller":
                p=root/"nested_origin.py";p.write_bytes(b"from lake import first,child\n"+p.read_bytes())
            if case=="typed_c3":
                (root/"source.py").write_text("class First:\n    def value(self): return 10\nclass Another:\n    def extra(self): return 20\n")
                (root/"leaf.py").write_text("from source import First\nfrom source import Another\nclass Child(First,Another): pass\n")
                (root/"plain").mkdir();(root/"plain/__init__.py").write_text("");(root/"plain/only.py").write_text("v=9\n")
                src.write_bytes(src.read_bytes()+b"from leaf import Child\nimport plain.only\nobj=Child()\ndef twice(x:int)->int: return x*2\nprint('typed-c3',obj.value(),obj.extra(),twice(6),plain.only.v)\nprint('cell',nested_origin.callback.__closure__[0].cell_contents)\n")
        return src
    def test(case,enable):
        label=("on" if enable else "off")
        evidence=proof/label/case/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=source_files(root,case)
            frozen={str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(root.rglob("*.py"))}
            locked={"mixed":"1a4f936382ac985bdfde059d066c0d281552fb4152c016f333f682aac3f0ba4b","safe":"b9dbdc29efcd0dd0ff0e72e3d171f9f383e29f6915349a4452835d88f0ecc1cc","named_pure":"ef4b17226f7bfcf10e8ec9a6814bce4766d574e79a3e77a855e7727f192acc0a","named_mixed":"2aa09a85882e60a4cb78bdd1f5cee5b6894c9e056988981815d19d02e054d912","relative_mixed":"6bf85b4c9666df8e108209bbb768d405b7c469d17c55000bb24ad35581a85289","raw":"73ebca5f4330de9e3c9dc2424651305ae636da616f1e016ca4fc60a79f9c91f5"}
            if case in locked:assert frozen["entry.py"]==locked[case],(case,frozen)
            print("MIX_HARD_SOURCE",label,case,frozen,flush=True)
            cp=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(p.returncode==0 and not p.stderr for p in cp) and cp[0].stdout==cp[1].stdout,(case,cp)
            target=(0,cp[0].stdout,b"")
            for tag,p in zip(("cp312","cp39"),cp):(evidence/(tag+".stdout")).write_bytes(p.stdout)
            print("MIX_HARD_CP",label,case,repr(target),flush=True)
            opts=["--native"]+(["--experimental-mixed-hard-families"] if enable else [])
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                result=(row["exit"],out,err)
                print("MIX_HARD_REAL",label,case,tag,repr(result),flush=True)
                return result
            # C3 transit is intentionally an AOT-only negative; JIT lacks that actual transit receipt.
            if case!="c3_conflict":
                observations=[run("default",[cli,*opts,"run",src] if enable else [cli,"run",src])]
                for pic in ("0","1"):observations.append(run("pic"+pic,[cli,*opts,"run",src],dict(env,RYUPY_PIC=pic)))
                if not enable or case in negative:
                    msg=experimental_block if enable else original_block
                    for code,out,err in observations:assert code==1 and not out and b"[E0100] Error:" in err and msg in err,(case,err)
                    p=run("pemade",[cli,*opts,"build",src,"-o",root/"PE"])
                    assert p[0]==1 and not p[1] and msg in p[2] and b"[E0100] Error:" in p[2],p
                else:
                    actual=observations[0];assert all(x==actual for x in observations)
                    if case in ("unproved","unproved_mixed"):
                        assert actual==(0,target[1].replace(b"ModuleNotFoundError\n",b"NotImplementedError\n"),b""),(case,actual,target)
                    elif case=="mixed":
                        assert target[1].endswith(b"nested descriptor True\n")
                        assert actual==(0,target[1].removesuffix(b"True\n")+b"AttributeError\n",b""),(actual,target)
                    else:assert actual==target,(case,actual,target)
                    assert run("pemade",[cli,*opts,"build",src,"-o",root/"PE"])[0]==0
                    pe=root/"PE/internal/entry.dll"
                    assert run("pe",["dotnet",pe])==actual
                    data=read_pe(reader,pe,evidence,"physical")
                    authority(data,case,actual,"jit")
                    if case=="class":audit(data)
                    if case in ("mixed","relative_mixed","context","unproved","unproved_mixed"):
                        relative_pe(inspector,pe,"unproved" if case=="unproved_mixed" else case,"mixed",evidence,"physical")
            b,exe=build_native(cli,src,root/"out",evidence,env,enable)
            if not enable or case in negative:
                msg=experimental_block if enable else original_block
                assert exe is None and b["status"]=="unsupported" and msg.decode() in b["detail"],(case,b)
                if case=="c3_conflict":assert "尚未证明硬家族与普通类/函数来源或包中转" in b["detail"],b
                assert not list(root.rglob("*.dll")) and not list(root.rglob("*.ilc.rsp")) and not any(p.is_file() for directory in root.rglob("entry.onefile") for p in directory.rglob("*"))
                print("MIX_HARD_REAL_REFUSAL",label,case,b,flush=True)
                return
            assert exe is not None,b
            attempt,=(root/"out/entry.build").glob("attempt-*")
            assert hashlib.sha256((attempt/"RyuPy.Runtime.dll").read_bytes()).hexdigest()==expected_rt
            rsp,=attempt.rglob("*.ilc.rsp")
            for key in ("entry.dll","RyuPy.Runtime.dll"):assert key in rsp.read_text(encoding="utf-8-sig")
            data=read_pe(reader,attempt/"entry.dll",evidence,"physical-aot")
            raw=(root/"out/entry.dist/ryupy-artifact.json").read_bytes();(evidence/"manifest.json").write_bytes(raw)
            manifest=json.loads(raw)
            authority(data,case,actual,"aot",manifest)
            if case=="class":audit(data)
            if case in ("mixed","relative_mixed","context","unproved","unproved_mixed"):
                relative_pe(inspector,attempt/"entry.dll","unproved" if case=="unproved_mixed" else case,"mixed",evidence,"physical-aot")
            if case in ("safe","raw"):
                assert manifest.get("default_source_plan") is None
                assert {m["module_name"] for m in manifest["module_locations"]}=={m["name"] for m in manifest["modules"]}
            if case=="typed_c3":
                print("MIX_HARD_TYPED_C3_PE",calls(data,"PyOps::PrepareSiblingClass["),flush=True)
                assert calls(data,"PyOps::PrepareSiblingClass[")
            assert all(hashlib.sha256((root/n).read_bytes()).hexdigest()==s for n,s in frozen.items())
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==actual,(row,streams,actual)
            loader_after_move(evidence,actual)
            print("MIX_HARD_ACTUAL_MOVED",label,case,"cp_equal",actual==target,repr(actual),flush=True)
    def invalid_requests():
        evidence=proof/"explicit-options"/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=source_files(root,"named_mixed")
            resource=root/"resources.json";resource.write_text('{"schema_version":1,"modules":[]}')
            flag="--experimental-mixed-hard-families"
            for case,cmd,needle in (
                ("no-native",[cli,flag,"run",src],flag.encode()),
                ("provider",[cli,"--native",flag,"--cpython-provider","auto","run",src],b"--cpython-provider"),
                ("resource",[cli,"--native",flag,"build",src,"--onefile","--resources",resource,"-o",root/"out"],flag.encode()),
                ("extra-root",[cli,"--native",flag,"run",src,"-I",root],flag.encode()),
                ("explicit-instance",[cli,"--native",flag,"--instance-module","nested_origin","run",src],experimental_block)
            ):
                row=native.run_process(cmd,root,env,evidence/case,120,evidence,check=False)
                out,err=native.streams(evidence,case)
                print("MIX_HARD_OPTION_REFUSAL",case,row["exit"],repr(out),repr(err),flush=True)
                assert row["failure"] is None and row["exit"]!=0 and not out and needle in err,(case,row,out,err)
            assert not list(root.rglob("*.dll"))
    failures=[]
    # 旧run51509231343的其它实物、负控及无flag守卫已经真绿；这里只补四个被验器阻断的实体。
    cases=[(x,True) for x in ("mixed","named_mixed","named_pure","typed_c3")]
    for case,enable in cases:
        try:test(case,enable)
        except Exception:traceback.print_exc();failures.append((case,enable))
    print("MIX_HARD_PHYSICAL_FAILURES",failures,flush=True)
    assert not failures
if __name__=="__main__":main()
