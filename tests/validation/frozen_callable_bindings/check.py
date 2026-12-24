"""实际固定双CP/旧CLI/候选默认/显式JIT与搬迁ELF、准确IL及CLR宿主；冷拒单列，绝不计CP兼容。"""
import hashlib,json,pathlib,shutil,subprocess,sys
root,work,old,default,feature,audit,cp39,cp312=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:])
fixtures=root/"tests/validation/frozen_callable_bindings";work.mkdir();source=work/"source";source.mkdir()
for path in fixtures.glob("*.py"):
    if path.name!="check.py":shutil.copy2(path,source/path.name)
def run(args,cwd=None,env=None,code=0):
    r=subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL_FROZEN",args[0],r.returncode,r.stdout,r.stderr[-700:],flush=True)
    if code is None:assert r.returncode!=0,(args,r.stdout,r.stderr)
    else: assert r.returncode==code,(args,r.stdout,r.stderr)
    return r
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
expected={}
for name in ("entry","controls","controls_native","guard","boundary"):
    a=run([cp39,"-EBS",source/(name+".py")],source)
    b=run([cp312,"-EBS",source/(name+".py")],source)
    assert (a.stdout,a.stderr)==(b.stdout,b.stderr) and not a.stderr
    expected[name]=a.stdout
old_guard=b"same True True\nstable accepted\ndynamic accepted\nFalse False 6 ('old', 5) 6\nhost replacement (3, 4)\n"
frozen_guard=b"same True True\nstable refused\ndynamic refused\nTrue True 6 ('old', 5) 6\nhost replacement (3, 4)\n"
old_boundary=b"initialization effect\n('unfrozen', 5) 6\n"
assert expected["guard"]!=old_guard and expected["guard"]!=frozen_guard and expected["boundary"]!=old_boundary
assert expected["controls"]==expected["controls_native"]
print("ACTUAL_EXPLICIT_NEGATIVE_IS_NOT_CP_COMPATIBILITY",flush=True)
def wanted(name,selected):
    if name=="guard":return frozen_guard if selected else old_guard
    if name=="boundary":return old_boundary
    return expected[name]
def methods(pe):
    image=json.loads(subprocess.check_output(["dotnet",audit,pe]));assert image["Sha256"].lower()==sha(pe)
    result={m["Name"]:m for m in image["Methods"]};assert len(result)==len(image["Methods"])
    return result
def method(image,suffix):
    result=[m for n,m in image.items() if suffix in n];assert len(result)==1,(suffix,[m["Name"] for m in result])
    return result[0]
def match_arm(m,name,op):
    il=m["IL"]
    i,=[i for i,x in enumerate(il[:-2]) if i>0 and x["Op"]=="ldstr" and x["Arg"]==name
        and il[i-1]["Op"].startswith("ldarg") and il[i+1]["Op"]=="call"
        and "SameName" in str(il[i+1]["Arg"]) and il[i+2]["Op"].startswith("brfalse")]
    arm=[x for x in il[i+3:] if x["Offset"]<il[i+2]["Arg"]]
    fld,=[x["Arg"] for x in arm if x["Op"]==op]
    return fld,arm
def old_guard_kind(image):
    il=method(image,"::__init_functions[")["IL"]
    kinds={"RegisterSourceLocated":0,"RegisterRetryAwareSourceLocated":1,"RegisterCallableRetrySourceLocated":2}
    actual=[kind for i,x in enumerate(il) for symbol,kind in kinds.items()
        if i>=8 and x["Op"]=="call" and ("::"+symbol+"[") in str(x["Arg"])
        and il[i-2]["Op"]=="ldftn" and "::__mod_set_1[" in str(il[i-2]["Arg"])]
    kind,=actual
    print("ACTUAL_ORIGINAL_MODULE_RETRY_GUARD",kind,flush=True)
    return kind
def audit_receipt(image,keys,module_name,expected_guard=None):
    init=method(image,"::__init_functions[")
    spots=[i for i,x in enumerate(init["IL"]) if x["Op"]=="call" and "::RegisterFrozenCallableSourceLocated" in str(x["Arg"])]
    assert len(spots)==bool(keys)
    if not keys:return
    i,=spots;il=init["IL"]
    assert il[i-2]["Op"]=="ldstr" and set(il[i-2]["Arg"].split("\0"))==set(keys)
    # PeAudit的InlineI8真实返回十进制字符串；另核原始真实CIL opcode和完整小端8字节。
    guard=il[i-1]; raw=bytes.fromhex(guard["Raw"])
    print("ACTUAL_FROZEN_REGISTRATION_GUARD_RAW",guard,flush=True)
    assert guard["Op"]=="ldc.i8" and guard["Arg"] in ("0","1","2")
    assert len(raw)==9 and raw[0]==0x21 and int.from_bytes(raw[1:],"little",signed=True)==int(guard["Arg"])
    assert int(guard["Arg"])==expected_guard
    context=il[max(0,i-22):i]
    print("ACTUAL_FROZEN_REGISTRATION_CONTEXT",context,flush=True)
    assert any(x["Op"]=="ldstr" and x["Arg"]==module_name for x in context)
    for at,callee in ((i-7,"::__mod_get_1["),(i-4,"::__mod_set_1["),(i-10,"::m1___module_main[")):
        assert il[at]["Op"]=="ldftn" and callee in str(il[at]["Arg"]),(callee,context)
    get=method(image,"::__mod_get_1[");setter=method(image,"::__mod_set_1[")
    for name in keys:
        got,_=match_arm(get,name,"ldsfld");wrote,arm=match_arm(setter,name,"stsfld")
        k,=[k for k,x in enumerate(arm) if x["Op"]=="call" and "RequireFrozenCallableValue" in str(x["Arg"])]
        assert got==wrote and k>=2 and arm[k-2]["Op"]=="ldsfld" and arm[k-2]["Arg"]==wrote and arm[k-1]["Op"]=="ldarg.2"
        assert any(x["Op"]=="stsfld" and x["Arg"]==wrote for x in arm[k+1:])
        print("ACTUAL_FROZEN_FIELD_RECEIPT",module_name,name,wrote,flush=True)
    controls=("solo",) if module_name=="subject" else ("defaulted","pause_target")
    for name in controls:
        _,arm=match_arm(setter,name,"stsfld")
        assert not any("RequireFrozenCallableValue" in str(x["Arg"]) for x in arm)
    print("ACTUAL_FROZEN_REGISTRATION",module_name,keys,int(guard["Arg"]),flush=True)
products=[];entry_images={};host_assets=None
arms=(
    ("old",old,False,("entry","controls_native","guard","boundary","controls")),
    ("default",default,False,("entry","guard")),
    ("featureoff",feature,False,("entry","guard")),
    ("frozen",feature,True,("entry","controls_native","guard","boundary","controls")),
)
# 保留原 controls.py 中 v17 尚缺的 gcd 真实负控；先完成所有JIT而不耗费物理构建掩盖首错。
negative={}
for arm,cli,selected,names in arms:
    flags=["--native"]+(["--native-frozen-callables"] if selected else [])
    for name in names:
        script=source/(name+".py")
        if name=="controls":
            r=run([cli,*flags,"run",script],source,code=1)
            assert not r.stdout and b"AttributeError: module 'math' has no attribute 'gcd'" in r.stderr
            negative[arm]=r.stderr
            print("ACTUAL_OLD_GCD_LIMIT_PRESERVED",arm,flush=True)
        else:
            r=run([cli,*flags,"run",script],source);assert r.stdout==wanted(name,selected) and not r.stderr
assert negative["old"]==negative["frozen"]
old_guard_kinds={}
# 先完成旧+新同一真实entry及各字段审计，避免临时产物再因末端验证器错误全部丢失。
physical=[(arm,cli,selected,name) for name in ("entry","controls_native","guard","boundary","controls")
          for arm,cli,selected,names in (arms[0],arms[3],arms[1],arms[2]) if name in names]
for arm,cli,selected,name in physical:
        flags=["--native"]+(["--native-frozen-callables"] if selected else [])
        script=source/(name+".py");correct=b"" if name=="controls" else wanted(name,selected)
        out=work/(arm+"-"+name);run([cli,*flags,"build",script,"--onefile","-o",out],source)
        rsp,=list((out/(name+".build")).rglob("*.ilc.rsp"))
        refs=[s.strip().removeprefix("-r:").strip('"') for s in rsp.read_text().splitlines()]
        pe,=[pathlib.Path(x) for x in refs if x.endswith("/"+name+".dll")]
        image=methods(pe)
        keys=("stable","same_target","dynamic") if selected and name in ("entry","guard") else ("quote",) if selected and name.startswith("controls") else ()
        if arm=="old" and name!="boundary":old_guard_kinds[name]=old_guard_kind(image)
        audit_receipt(image,keys,"behavior" if name.startswith("controls") else "subject",old_guard_kinds.get(name))
        if name=="entry":entry_images[arm]=image
        if arm=="frozen" and name=="entry":
            host_assets=work/"host-assets";host_assets.mkdir()
            runtime,=sorted(set(pathlib.Path(x).resolve() for x in refs if x.endswith("/RyuPy.Runtime.dll")))
            for path in (pe,runtime):
                shutil.copy2(path,host_assets/path.name);assert sha(host_assets/path.name)==sha(path)
            depnames=("Microsoft.Data.Sqlite.dll","SQLitePCLRaw.core.dll","SQLitePCLRaw.batteries_v2.dll","SQLitePCLRaw.provider.e_sqlite3.dll")
            for dep in depnames:
                actual,=sorted(set(pathlib.Path(x).resolve() for x in refs if pathlib.Path(x).name==dep))
                shutil.copy2(actual,host_assets/dep);assert sha(actual)==sha(host_assets/dep)
                print("ACTUAL_FROZEN_HOST_ASSET",dep,sha(actual),flush=True)
            print("ACTUAL_FROZEN_HOST_ILC",sha(pe),sha(runtime),flush=True)
        exe=out/(name+".onefile")/name;assert list(exe.parent.iterdir())==[exe]
        moved=work/("moved-"+arm+"-"+name);moved.mkdir();app=moved/"app";shutil.copy2(exe,app);shutil.rmtree(out)
        products.append((app,moved,correct,arm,name,1 if name=="controls" else 0,negative.get(arm,b"") if name=="controls" else b""))
def method_contracts(image):return {n:(m["Signature"],m["IL"]) for n,m in image.items()}
assert method_contracts(entry_images["old"])==method_contracts(entry_images["default"])==method_contracts(entry_images["featureoff"])
for name in ("inside","inside_same","inside_dynamic","stable","same_target","dynamic"):
    exact="RyuPy.Generated.Module::m1_"+name+"["
    base=method(entry_images["old"],exact);new=method(entry_images["frozen"],exact)
    assert (base["Signature"],base["IL"])==(new["Signature"],new["IL"]),(name,base["IL"],new["IL"])
    print("ACTUAL_FROZEN_HOT_IL_UNCHANGED",name,flush=True)

# 真实旧实例路径只在不选实验时使用；禁止把显式实例/外来provider变成冻结Legacy。
for cli,flags in ((default,["--native","--native-frozen-callables"]),(feature,["--native-frozen-callables"]),
                  (feature,["--native","--native-frozen-callables","--instance-module","subject"]),
                  (feature,["--native","--native-frozen-callables","--cpython-provider",str(work/"absent-provider.json")])):
    r=run([cli,*flags,"run",source/"entry.py"],source,code=None);assert not r.stdout
for cli in (old,feature):
    r=run([cli,"--native","--instance-module","subject","run",source/"entry.py"],source)
    assert r.stdout==expected["entry"] and not r.stderr

assert host_assets is not None
host=work/"host"
run(["dotnet","build",fixtures/"Host.csproj","-c","Release","-o",host,
    "-p:ActualRuntime="+str(host_assets/"RyuPy.Runtime.dll"),"-p:ActualAssets="+str(host_assets)],root)
deps=json.loads((host/"Host.deps.json").read_text())
runtime_deps={pathlib.Path(n).name for target in deps["targets"].values() for comp in target.values() for n in comp.get("runtime",{})}
for n in ("RyuPy.Runtime.dll",*depnames):
    assert n in runtime_deps and sha(host/n)==sha(host_assets/n)
shutil.rmtree(source)
for app,moved,correct,arm,name,code,stderr in products:
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),
         "PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    r=run([app],moved/"empty",env,code=code);assert (r.stdout,r.stderr)==(correct,stderr)
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_FROZEN_MOVED_ONEFILE",arm,name,sha(app),flush=True)
r=run(["dotnet",host/"Host.dll",host_assets/"entry.dll",sha(host_assets/"RyuPy.Runtime.dll")],work/"moved-frozen-entry"/"empty")
assert b"ACTUAL_HOST_FROZEN_COMPLETE" in r.stdout and not r.stderr
print("COMPLETE_EXPLICIT_FROZEN_CALLABLE_CONTRACT",flush=True)
