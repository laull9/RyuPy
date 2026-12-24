"""仅恢复上一真实14 ELF与6实际ILC host assets；校原归档和白名单，不重建物理产品。"""
import hashlib,json,pathlib,shutil,stat,subprocess,sys,zipfile
root,work,archive,meta,old,default,feature,audit,abi_audit,cp39,cp312=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:])
work.mkdir();fixtures=root/"tests/validation/frozen_callable_bindings"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
metadata=json.loads(meta.read_text())
assert metadata["id"]==17730732925 and metadata["name"]=="exact-frozen-moved-physical-receipts" and not metadata["expired"]
assert metadata["workflow_run"]["id"]==51494413742 and metadata["workflow_run"]["head_sha"]=="b3ca166ff3ce0638071d3f269619fda7e4e00d8f"
assert metadata["size_in_bytes"]==archive.stat().st_size==226627710
digest="6df4a264699a37304ce2d758d5c2c5180cc6f44c37b55d6e542062225d762a53"
assert metadata.get("digest","sha256:"+digest)=="sha256:"+digest and sha(archive)==digest
print("ACTUAL_SOURCE_ARTIFACT_ZIP",metadata["id"],metadata["workflow_run"]["id"],sha(archive),flush=True)
arms={"old":("entry","controls_native","guard","boundary","controls"),"default":("entry","guard"),
      "featureoff":("entry","guard"),"frozen":("entry","controls_native","guard","boundary","controls")}
assets={
    "entry.dll":"47296582ea126d565a6c3fa0386df2bfccc6c5e92f1ac089c3f7d7ed687ced43",
    "RyuPy.Runtime.dll":"94b52f7432adff00a7ce8fa165a9e36546e35da3aea8868181d2cf483d57e2d9",
    "Microsoft.Data.Sqlite.dll":"6db4849bbdfd10a8f675cbd30f188903b9e1c193894c9d30f84bdbc41442e202",
    "SQLitePCLRaw.core.dll":"50c999a1ab2afeacc93bce5ac2948d3bb630d99d23efc3cfcbd8bc11d3426eb7",
    "SQLitePCLRaw.batteries_v2.dll":"bc69777001eb4db81c580f62835396f67e74aaa381eef446193a904499d5310b",
    "SQLitePCLRaw.provider.e_sqlite3.dll":"02ad639f45a26de1919ffbb6696bdb399ad01afc149970a163c3867162f310b3",
}
apps={f"moved-{arm}-{name}/app":(arm,name) for arm,names in arms.items() for name in names}
assert len(apps)==14
expected_members=set(apps)|{"host-assets/"+n for n in assets}
with zipfile.ZipFile(archive) as z:
    entries=[i for i in z.infolist() if not i.is_dir()]
    prefix="actual/" if all(i.filename.startswith("actual/") for i in entries) else ""
    names=[i.filename.removeprefix(prefix) for i in entries]
    assert len(names)==len(set(names))==20 and set(names)==expected_members,names
    for name,info in zip(names,entries):
        assert stat.S_IFMT(info.external_attr>>16) in (0,stat.S_IFREG)
        path=work/name;path.parent.mkdir(parents=True,exist_ok=True)
        with z.open(info) as inp,path.open("xb") as out:shutil.copyfileobj(inp,out)
        if name in apps:path.chmod(0o755)
        print("ACTUAL_RECOVERED_MEMBER",name,path.stat().st_size,sha(path),flush=True)
host_assets=work/"host-assets"
for name,digest in assets.items():assert sha(host_assets/name)==digest
app_digests={p:sha(work/p) for p in apps}
source=work/"source";source.mkdir()
for p in fixtures.glob("*.py"):
    if p.name!="check.py":shutil.copy2(p,source/p.name)
def run(args,cwd=None,env=None,code=0):
    r=subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL_FROZEN_RESUME",args[0],r.returncode,r.stdout,r.stderr[-700:],flush=True)
    if code is not None:assert r.returncode==code,(args,r.stdout,r.stderr)
    return r
oracle={}
for name in ("entry","controls","controls_native","guard","boundary"):
    a=run([cp39,"-EBS",source/(name+".py")],source)
    b=run([cp312,"-EBS",source/(name+".py")],source)
    assert (a.stdout,a.stderr)==(b.stdout,b.stderr) and not a.stderr
    oracle[name]=a.stdout
assert oracle["controls"]==oracle["controls_native"]
old_guard=b"same True True\nstable accepted\ndynamic accepted\nFalse False 6 ('old', 5) 6\nhost replacement (3, 4)\n"
frozen_guard=b"same True True\nstable refused\ndynamic refused\nTrue True 6 ('old', 5) 6\nhost replacement (3, 4)\n"
old_boundary=b"initialization effect\n('unfrozen', 5) 6\n"
gcd_error=b'Traceback (most recent call last):\n  File "controls.py", line 6, in <module>\nAttributeError: module \'math\' has no attribute \'gcd\'\n'
assert oracle["guard"] not in (old_guard,frozen_guard) and oracle["boundary"]!=old_boundary
def wanted(arm,name):
    if name=="controls":return 1,b"",gcd_error
    if name=="guard":return 0,frozen_guard if arm=="frozen" else old_guard,b""
    if name=="boundary":return 0,old_boundary,b""
    return 0,oracle[name],b""
failures=[]
# 只有这一个旧真 NativeAOT witness需重建：前次保留原frozen ILC输入但旧PE已按测试清理。
try:
    old_out=work/"old-entry-witness"
    run([old,"--native","build",source/"entry.py","--onefile","-o",old_out],source)
    rsp,=list((old_out/"entry.build").rglob("*.ilc.rsp"))
    pe,=[pathlib.Path(x.removeprefix("-r:").strip('"')) for x in rsp.read_text().splitlines()
         if x.removeprefix("-r:").strip('"').endswith("/entry.dll")]
    def image(p):
        v=json.loads(subprocess.check_output(["dotnet",audit,p]));assert v["Sha256"].lower()==sha(p)
        return v["Methods"]
    a,b=image(pe),image(host_assets/"entry.dll")
    for name in ("inside","inside_same","inside_dynamic","stable","same_target","dynamic"):
        exact="RyuPy.Generated.Module::m1_"+name+"["
        previous,=[m for m in a if m["Name"].startswith(exact)]
        current,=[m for m in b if m["Name"].startswith(exact)]
        assert (previous["Name"],previous["Signature"],previous["IL"])==(current["Name"],current["Signature"],current["IL"]),(name,previous,current)
        print("ACTUAL_RECOVERED_EXACT_HOT_IL_UNCHANGED",previous["Name"],flush=True)
    print("ACTUAL_NECESSARY_OLD_WITNESS_SHA",sha(pe),flush=True)
    shutil.rmtree(old_out)
except Exception as e:failures.append(("hot_witness",str(e)))
# 补前次热名匹配停止之前未运行的CLI与旧显式实例控制。
for cli,flags in ((default,["--native","--native-frozen-callables"]),(feature,["--native-frozen-callables"]),
                  (feature,["--native","--native-frozen-callables","--instance-module","subject"]),
                  (feature,["--native","--native-frozen-callables","--cpython-provider",str(work/"absent-provider.json")])):
    try:
        r=run([cli,*flags,"run",source/"entry.py"],source,code=None);assert r.returncode!=0 and not r.stdout
    except Exception as e:failures.append(("cli-negative",str(e)))
for cli in (old,feature):
    try:
        r=run([cli,"--native","--instance-module","subject","run",source/"entry.py"],source);assert r.stdout==oracle["entry"] and not r.stderr
    except Exception as e:failures.append(("old-instance",str(e)))
# 原runner和原源码/构建目录均不存在；本次额外对照源与构建也全部清除。
shutil.rmtree(source)
if (work/"old-entry-witness").exists():shutil.rmtree(work/"old-entry-witness")
assert not source.exists() and not (work/"old-entry-witness").exists()
for relative,(arm,name) in apps.items():
    app=work/relative;moved=app.parent
    try:
        assert sha(app)==app_digests[relative] and list(moved.iterdir())==[app]
        for n in ("empty","home","tmp"):(moved/n).mkdir()
        env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),
             "PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
        code,out,err=wanted(arm,name);r=run([app],moved/"empty",env,code=None)
        assert (r.returncode,r.stdout,r.stderr)==(code,out,err),(arm,name,r.returncode,r.stdout,r.stderr)
        logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
        assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
        print("ACTUAL_RESUMED_SOURCE_DELETED_ONEFILE",arm,name,sha(app),[sha(x) for x in sorted(logs)],flush=True)
    except Exception as e:failures.append((relative,str(e)))
try:
    run(["dotnet",abi_audit,host_assets/"entry.dll",host_assets/"RyuPy.Runtime.dll"],work)
    for name,digest in assets.items():assert sha(host_assets/name)==digest
    host=work/"host"
    run(["dotnet","build",fixtures/"Host.csproj","-c","Release","-o",host,
        "-p:ActualRuntime="+str(host_assets/"RyuPy.Runtime.dll"),"-p:ActualAssets="+str(host_assets)],root)
    deps=json.loads((host/"Host.deps.json").read_text())
    runtime_deps={pathlib.Path(n).name for target in deps["targets"].values() for comp in target.values() for n in comp.get("runtime",{})}
    for name,digest in assets.items():
        if name!="entry.dll":assert name in runtime_deps and sha(host/name)==digest
    r=run(["dotnet",host/"Host.dll",host_assets/"entry.dll",sha(host_assets/"RyuPy.Runtime.dll")],work/"moved-frozen-entry"/"empty")
    assert b"ACTUAL_HOST_FROZEN_COMPLETE" in r.stdout and not r.stderr
except Exception as e:failures.append(("actual_host",str(e)))
print("ACTUAL_RESUME_FAILURES",failures,flush=True)
assert not failures
print("COMPLETE_EXACT_FROZEN_ARTIFACT_PHYSICAL_PROOF",flush=True)
