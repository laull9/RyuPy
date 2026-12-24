"""实际v17的 CLR宿主公开 API 旧行为探针；语言CP只核原Python入口，不声称CP有宿主API。"""
import hashlib,json,pathlib,shutil,subprocess,sys
root,work,cli,audit,cp39,cp312=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:])
fixtures=root/"tests/validation/v17_host_callable_overlay"
work.mkdir();src=work/"source";src.mkdir()
for name in ("entry.py","subject.py"):shutil.copy2(fixtures/name,src/name)
def run(args,cwd=None,env=None):
    r=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True)
    print("ACTUAL",args[0],r.returncode,r.stdout,r.stderr,flush=True)
    assert r.returncode==0,(args,r.stdout,r.stderr)
    return r
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
cp=run([cp39,"-EBS",src/"entry.py"],src)
assert not cp.stderr
for executable in (cp312,):
    r=run([executable,"-EBS",src/"entry.py"],src);assert (r.stdout,r.stderr)==(cp.stdout,cp.stderr)
r=run([cli,"--native","run",src/"entry.py"],src);assert (r.stdout,r.stderr)==(cp.stdout,cp.stderr)
out=work/"physical"
run([cli,"--native","build",src/"entry.py","--onefile","-o",out],src)
rsp,=list((out/"entry.build").rglob("*.ilc.rsp"))
refs=[s.strip().removeprefix("-r:").strip('"') for s in rsp.read_text().splitlines()]
pe,=[pathlib.Path(x) for x in refs if x.endswith("/entry.dll")]
runtime,=sorted(set(pathlib.Path(x).resolve() for x in refs if x.endswith("/RyuPy.Runtime.dll")))
image=json.loads(subprocess.check_output(["dotnet",audit,pe]));assert image["Sha256"].lower()==sha(pe)
methods=image["Methods"]
def method(suffix):
    matches=[m for m in methods if suffix in m["Name"]]
    assert len(matches)==1,(suffix,matches)
    return matches[0]
get=method("::__mod_get_1[");setter=method("::__mod_set_1[")
for name in ("stable","same_target","dynamic","solo"):
    fields=[]
    for m,op in ((get,"ldsfld"),(setter,"stsfld")):
        il=m["IL"]
        i,=[i for i,x in enumerate(il[:-2]) if i>0 and x["Op"]=="ldstr" and x["Arg"]==name
                and il[i-1]["Op"].startswith("ldarg") and il[i+1]["Op"]=="call"
                and "SameName" in str(il[i+1]["Arg"]) and il[i+2]["Op"].startswith("brfalse")]
        branch=il[i+2]
        print("ACTUAL_HOST_MATCH_ARM",m["Name"],il[i-1:i+3],flush=True)
        field,=[x["Arg"] for x in il[i+1:] if x["Offset"]<branch["Arg"] and x["Op"]==op]
        fields.append(field)
    assert fields[0]==fields[1],(name,fields)
    print("ACTUAL_HOST_SLOT_FIELD",name,fields[0],flush=True)
for name,target in (("inside","stable"),("inside_same","same_target"),("inside_dynamic","dynamic")):
    m=method("_"+name+"[")
    calls=[i["Arg"] for i in m["IL"] if i["Op"]=="call" and ("_"+target+"[") in str(i["Arg"])]
    assert len(calls)==1
    if name!="inside_dynamic":assert "Int64" in m["Signature"] and "Int64" in calls[0]
    else:assert any(x["Op"]=="ldsfld" and "__origin_" in str(x["Arg"]) for x in m["IL"])
    print("ACTUAL_HOST_DIRECT_PE",name,m["Signature"],calls,flush=True)
print("ACTUAL_HOST_ILC_SHA",sha(pe),sha(runtime),flush=True)

# 实际ILC输入PE和Runtime原字节复制，宿主项目显式引用这份同SHA文件。
assets=work/"managed";assets.mkdir()
shutil.copy2(pe,assets/"entry.dll")
shutil.copy2(runtime,assets/"RyuPy.Runtime.dll")
assert sha(assets/"entry.dll")==sha(pe) and sha(assets/"RyuPy.Runtime.dll")==sha(runtime)
# 文件实际存在还不足以参与 .NET default AssemblyLoadContext 探测。用实际ILC引用生成宿主自己的 deps metadata。
dependency_names=("Microsoft.Data.Sqlite.dll","SQLitePCLRaw.core.dll","SQLitePCLRaw.batteries_v2.dll","SQLitePCLRaw.provider.e_sqlite3.dll")
for name in dependency_names:
    actual,=sorted(set(pathlib.Path(x).resolve() for x in refs if pathlib.Path(x).name==name))
    shutil.copy2(actual,assets/name);assert sha(assets/name)==sha(actual)
    print("ACTUAL_HOST_DEPENDENCY",name,sha(actual),flush=True)
host=work/"host";run(["dotnet","build",fixtures/"Host.csproj","-c","Release","-o",host,
    "-p:ActualRuntime="+str(assets/"RyuPy.Runtime.dll"),"-p:ActualAssets="+str(assets)],root)
assert sha(host/"RyuPy.Runtime.dll")==sha(runtime)
deps=json.loads((host/"Host.deps.json").read_text())
runtime_deps={pathlib.Path(name).name for target in deps["targets"].values() for component in target.values() for name in component.get("runtime",{})}
for name in dependency_names:
    assert name in runtime_deps and sha(host/name)==sha(assets/name),(name,runtime_deps)
print("ACTUAL_HOST_DEPS_METADATA",sorted(runtime_deps),flush=True)
moved=work/"moved";moved.mkdir();app=moved/"app";exe=out/"entry.onefile"/"entry"
assert list(exe.parent.iterdir())==[exe];shutil.copy2(exe,app);shutil.rmtree(src);shutil.rmtree(out)
for n in ("empty","home","tmp"):(moved/n).mkdir()
env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
r=run([app],moved/"empty",env);assert (r.stdout,r.stderr)==(cp.stdout,cp.stderr)
logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
print("ACTUAL_SOURCE_DELETED_ONEFILE_BASELINE",sha(app),flush=True)
# CLR宿主探针独立记录，不能把它称为CPython语言层功能。
r=run(["dotnet",host/"Host.dll",assets/"entry.dll",sha(assets/"RyuPy.Runtime.dll")],moved/"empty")
assert b"COMPLETE_ACTUAL_V17_HOST_OVERLAY_DIAGNOSIS" in r.stdout and not r.stderr
