"""共同真实Runtime资产资格：现有RYUPY_RUNTIME_DIR开发覆盖、非默认、没有计时或分配测量。"""
import hashlib,json,os,pathlib,platform,re,shutil,statistics,subprocess as sp,sys
P=pathlib.Path;med=statistics.median;H=lambda b:hashlib.sha256(b).hexdigest()
root,old,work,cp39,cp312,audit=map(lambda p:P(p).resolve(),sys.argv[1:])
out=work/"receipts";out.mkdir(parents=True)
src=root/"tests/validation/public_dynamic_common_asset"
base="c1e8d85892e79cfb02b8fee825aa9915e8143b66";base_tree="337e41fbf7a6980f1ab90246415d0babe7171528"
product="399a0f450148f0f881750ad80d57163b6981c10b";product_tree="27dc400e5b3e2720a5b4c6304cdfa81bef269c06"
assert sys.platform=="linux" and platform.machine()=="x86_64" and __debug__
def save(name,data):
    with (out/name).open("x") as f:json.dump(data,f,sort_keys=True,indent=2)
def sha(path):return H(path.read_bytes())
base_env={k:v for k,v in os.environ.items() if not k.startswith(("RYUPY_","DOTNET_EventPipe","PYTHONWARNINGS","PYTHONPATH"))}
base_env.update(PYTHONHASHSEED="0",PYTHON_COLORS="0",PYTHONDONTWRITEBYTECODE="1")
def run(cmd,cwd=None,env=None,timeout=900):
    r=sp.run(list(map(str,cmd)),cwd=cwd,env=base_env if env is None else env,capture_output=True,timeout=timeout)
    print("RUN",str(cmd[0]),r.returncode,len(r.stdout),H(r.stdout),len(r.stderr),r.stderr[-300:],flush=True)
    return r
def ok(cmd,cwd=None,env=None):
    r=run(cmd,cwd,env);assert r.returncode==0,(cmd,r.stdout,r.stderr)
    return r
def git(repo,*args):return ok(["git",*args],repo).stdout.decode().strip()
def same_source():
    assert git(old,"rev-parse","HEAD")==base and git(old,"rev-parse","HEAD^{tree}")==base_tree
    assert git(root,"rev-parse","HEAD^")==product and git(root,"rev-parse","HEAD^^{tree}")==product_tree
    assert not git(root,"diff","HEAD^","HEAD","--","crates","runtime","tests/benchmarks","Cargo.lock")
    assert not git(root,"diff",base,product,"--","runtime","tests/benchmarks/calls.py","Cargo.lock")
    assert not git(old,"status","--porcelain","--untracked-files=no")
    assert not git(root,"status","--porcelain","--untracked-files=no")
same_source()
def clean_env(home,tmp):
    return {"PATH":"","LC_ALL":"C.UTF-8","HOME":str(home),"TMPDIR":str(tmp),
            "PYTHONHOME":"/absent","DOTNET_ROOT":"/absent"}
p_original=old/"tests/benchmarks/calls.py"
original=p_original.read_bytes()
assert original==(root/"tests/benchmarks/calls.py").read_bytes()
marker=b"total = 0\n"
assert original.count(marker)==1
head,body=original.split(marker,1)
# 重复驱动只在自然原循环/输出外加重复暴露；原1x源整个保持逐字未改。
repeat=head+b"import sys\nfor exposure in range(int(sys.argv[1])):\n"+b"".join(b"    "+line for line in (marker+body).splitlines(keepends=True))
fixture={"original":original,"repeat":repeat,"identity":(src/"identity.py").read_bytes()}
oracle_root=work/"oracle";oracle_root.mkdir()
for label,content in fixture.items():(oracle_root/(label+".py")).write_bytes(content)
for path,version in [(cp39,"3.9.25"),(cp312,"3.12.13")]:
    assert ok([path,"-IS","-c","import platform; print(platform.python_version())"]).stdout.decode().strip()==version
def cp(label,n):
    args=[str(n)] if label=="repeat" else []
    a=ok([cp39,"-EBS",oracle_root/(label+".py"),*args],oracle_root)
    b=ok([cp312,"-EBS",oracle_root/(label+".py"),*args],oracle_root)
    assert (a.stdout,a.stderr)==(b.stdout,b.stderr) and not a.stderr
    return a.stdout
expected={"original":cp("original",0),"identity":cp("identity",0)}
for n in (1,2,3):assert cp("repeat",n)==expected["original"]*n
for label,output in expected.items():(out/("oracle-"+label+".stdout")).write_bytes(output)
save("source.json",{"old":base,"new":product,"original_sha":H(original),"repeat_sha":H(repeat),"identity_sha":H(fixture["identity"]),"original_output_sha":H(expected["original"])})
def embedded(repo):
    payload,=list((repo/"target/release/build").glob("ryupy-driver-*/out/runtime_payload.rs"))
    files={}
    for line in payload.read_text().splitlines():
        match=re.fullmatch(r'\((".*?"), include_bytes!\((".*?")\)\),',line)
        if match:
            name=json.loads(match[1]);path=P(json.loads(match[2]))
            assert path.is_file() and path.resolve()==(payload.parent/"dotnet-artifacts/bin/RyuPy.CPython/release"/name).resolve()
            assert not P(name).is_absolute() and ".." not in P(name).parts and name not in files
            files[name]=path
    assert len(files)==9 and "RyuPy.Runtime.dll" in files and "RyuPy.CPython.dll" in files
    return files
old_payload=embedded(old);new_payload=embedded(root)
old_assets={name:sha(path) for name,path in old_payload.items()}
new_assets={name:sha(path) for name,path in new_payload.items()}
assert old_assets.keys()==new_assets.keys()
runtime_tree=git(old,"rev-parse","HEAD:runtime");assert runtime_tree==git(root,"rev-parse","HEAD:runtime")
canonical=json.dumps(old_assets,sort_keys=True,separators=(",",":")).encode()
address=H(canonical);asset_dir=work/"content-runtime"/address;asset_dir.mkdir(parents=True)
for name,source in old_payload.items():
    path=asset_dir/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,path);path.chmod(0o444)
for directory in sorted([x for x in asset_dir.rglob("*") if x.is_dir()],key=lambda x:-len(x.parts)):
    directory.chmod(0o555)
asset_dir.chmod(0o555)
def verify_asset():
    assert {str(x.relative_to(asset_dir)):sha(x) for x in asset_dir.rglob("*") if x.is_file()}==old_assets
verify_asset()
version=ok(["dotnet","--version"]).stdout.decode().strip();assert version=="10.0.403"
save("runtime-asset.json",{"address":address,"source_runtime_tree":runtime_tree,"source_product":base,"sdk":version,
     "asset":old_assets,"default_old_embedded":old_assets,"default_candidate_embedded":new_assets,
     "default_old_cli":sha(old/"target/release/ryupy"),"default_candidate_cli":sha(root/"target/release/ryupy"),
     "mode":"existing RYUPY_RUNTIME_DIR developer override only; original products unchanged"})
print("ACTUAL_COMMON_RUNTIME_ASSET",address,runtime_tree,old_assets["RyuPy.Runtime.dll"],flush=True)
shared_env={**base_env,"RYUPY_RUNTIME_DIR":str(asset_dir)}
targets={};assets={}
save("compiler.json",{"C":sha(old/"target/release/ryupy"),"R":sha(root/"target/release/ryupy")})
for arm,repo in (("C",old),("R",root)):
    cli=repo/"target/release/ryupy";assert cli.is_file()
    for label,content in fixture.items():
        d=work/(arm+"-"+label);d.mkdir()
        f=d/(label+".py");f.write_bytes(content)
        args=["1"] if label=="repeat" else []
        # CLI wrapper不能传argv的旧产品不做虚假JIT；物理 repeat 真实外部argv，下方固定原件、identity真实JIT。
        if label!="repeat":
            jit=ok([cli,"--native","run",f],d)
            assert (jit.stdout,jit.stderr)==(expected[label],b"")
            shared_jit=ok([cli,"--native","run",f],d,shared_env)
            assert (shared_jit.stdout,shared_jit.stderr)==(expected[label],b"")
            verify_asset()
        target=d/"out"
        ok([cli,"--native","build",f,"--onefile","-o",target],d,shared_env)
        verify_asset()
        rsp=list((target/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
        refs=[s.strip().removeprefix("-r:").strip('"') for s in rsp[0].read_text().splitlines()]
        pe,=[P(x) for x in refs if x.endswith("/"+label+".dll")]
        runtimes=sorted(set(P(x).resolve() for x in refs if x.endswith("/RyuPy.Runtime.dll")))
        runtime,=runtimes
        assert pe.is_file() and runtime.is_file()
        assert sha(runtime)==old_assets["RyuPy.Runtime.dll"],(label,arm,runtime)
        for ref in map(P,refs):
            if ref.name in old_assets:assert sha(ref)==old_assets[ref.name]
        print("ACTUAL_SHARED_ILC_RUNTIME",arm,label,sha(runtime),flush=True)
        image=json.loads(ok(["dotnet",audit,pe]).stdout)
        assert image["Sha256"].lower()==sha(pe)
        asset={"pe":sha(pe),"runtime":sha(runtime),"source":H(content)}
        if label=="identity":
            m=next(m for m in image["Methods"] if "::m" in m["Name"] and "_hot_identity[" in m["Name"])
            il=m["IL"];assert any(i["Op"]=="call" and "_leaf_identity[" in str(i["Arg"]) for i in il)
            assert not any(i["Op"] in ("newobj","newarr","box") for i in il)
            guards=[i for i in il if i["Op"]=="call" and "PyOps::Is[" in str(i["Arg"])]
            assert len(guards)==(1 if arm=="R" else 0)
            save(arm+"-hot-il.json",m)
        moved=work/("moved-"+arm+"-"+label);moved.mkdir()
        exe=target/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
        app=moved/"app";shutil.copy2(exe,app);shutil.rmtree(d)
        for n in ("empty","home","tmp"):(moved/n).mkdir()
        env=clean_env(moved/"home",moved/"tmp")
        logs={**env,"LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
        got=ok([app,*args],moved/"empty",logs)
        want=expected["original"] if label=="repeat" else expected[label]
        assert (got.stdout,got.stderr)==(want,b"")
        loader_paths=sorted(moved.glob("ld.*"));assert len(loader_paths)>=2 and all(x.stat().st_size for x in loader_paths)
        assert not any(token in x.read_text(errors="replace").lower() for x in loader_paths for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
        for i,log in enumerate(loader_paths):shutil.copy2(log,out/("%s-%s-loader-%d.log"%(arm,label,i)))
        asset["exe"]=sha(app);asset["loader"]=[sha(x) for x in loader_paths]
        targets[arm,label]=(app,moved/"empty",env);assets[arm,label]=asset
        if label=="repeat":
            for n in (2,3):
                observed=ok([app,str(n)],moved/"empty",env)
                assert (observed.stdout,observed.stderr)==(expected["original"]*n,b"")
save("assets.json",{"|".join(k):v for k,v in assets.items()})
assert len(set(v["runtime"] for v in assets.values()))==1
assert len(assets)==6
verify_asset();same_source()
print("COMPLETE_COMMON_RUNTIME_ACTUAL_ELIGIBILITY_NO_TIMING",address,flush=True)
