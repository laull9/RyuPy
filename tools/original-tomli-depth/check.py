"""原版Tomli完整配置与合规语料的双CPython/严格原生实际深度；不是性能测试。"""
import hashlib,json,os,re,runpy,shutil,sys,tempfile
from pathlib import Path

ROOT=Path.cwd()
H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,UPSTREAM,OUT=sys.argv[1:]
CLI=str(Path(CLI).resolve())
UPSTREAM=Path(UPSTREAM).resolve(strict=True)
OUT=Path(OUT);OUT.mkdir()
cp={"39":os.path.abspath(CP39),"312":os.path.abspath(CP312)}
a=runpy.run_path(str(H/"archive.py"))
acquire,tree,WHEEL,VERSION=(a[k] for k in ("acquire","tree","WHEEL","VERSION"))
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,provenance,payload=(h[k] for k in ("digest","run","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_","UV_","PIP_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONDONTWRITEBYTECODE="1",UV_NO_CACHE="1")

def triple(p):
    return p.returncode,p.stdout,p.stderr

def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("TOMLI_RAW",label,p.returncode,p.stdout[:12000],p.stderr[:16000],
          "stdout_B",len(p.stdout),"stderr_B",len(p.stderr),
          "stdout_sha256",hashlib.sha256(p.stdout).hexdigest(),
          "stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    return p

def checked(label,args,cwd,environment,timeout=300):
    p=raw(label,run(args,cwd,environment,timeout=timeout))
    assert p.returncode==0,(label,p.returncode)
    return p

def records(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    if q.returncode:
        print("ACTUAL_PE_DECODER_REJECTED",label,q.returncode,q.stderr,flush=True)
        raise AssertionError("unverified native product; no alternate decoder")
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[]
    for m in d["methods"]:
        for i in (m.get("body") or {}).get("instructions",[]):
            t=i.get("target",{})
            if t.get("owner")=="RyuPy.Runtime.PyModules" and t.get("name","").startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
    rows=json.loads(manifest.read_bytes())["modules"]
    assert regs and {"__main__","tomli","tomli._parser"}<={r["name"] for r in rows},(regs,rows)
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,modules=rows),indent=2))
    print("TOMLI_ACTUAL_ENTRY_PE",label,digest(pe),"register",regs,"modules",rows,flush=True)

provenance.__globals__["verify_register"]=records

def artifacts(where):
    return sorted(str(p.relative_to(where)) for p in where.rglob("*") if p.is_file() and
                  (p.suffix.lower()==".dll" or p.name.endswith(".ilc.rsp") or p.name=="entry"))

def static(label,p,where):
    first=re.search(rb"\[E\d+\] Error: [^\n]+",p.stderr)
    found=artifacts(where)
    if first:
        assert p.returncode!=0 and not found,(label,found)
        print("TOMLI_STATIC_FIRST_WALL",label,p.returncode,first.group(0),found,flush=True)
        return True
    print("TOMLI_NONSTATIC_STATUS",label,p.returncode,found,flush=True)
    return False

def oracle_collection(exe,tag,upstream):
    # 调用未修改的原 test_data.py 自身的glob、MissingFile、编码过滤条件；不造语料。
    code="""import json
from tests import test_data as t
from pathlib import Path
root=t.DATA_DIR.resolve()
def rel(p): return p.resolve().relative_to(root).as_posix()
valid=[rel(p) for p,e in zip(t.VALID_FILES,t.VALID_FILES_EXPECTED) if not isinstance(e,t.MissingFile)]
missing=[rel(p) for p,e in zip(t.VALID_FILES,t.VALID_FILES_EXPECTED) if isinstance(e,t.MissingFile)]
invalid=[]; nonutf8=[]
for p in t.INVALID_FILES:
    try: p.read_bytes().decode()
    except UnicodeDecodeError: nonutf8.append(rel(p))
    else: invalid.append(rel(p))
print(json.dumps(dict(valid=sorted(valid),missing=sorted(missing),invalid=sorted(invalid),nonutf8=sorted(nonutf8))))
"""
    obj=json.loads(checked("cp"+tag+"-original-data-collection",[exe,"-B","-c",code],upstream,env).stdout)
    assert obj["valid"] and obj["invalid"] and all(len(v)==len(set(v)) for v in obj.values()),obj
    print("TOMLI_ORIGINAL_COLLECTION",tag,{k:len(v) for k,v in obj.items()},flush=True)
    return obj

def install_oracles(wheel,ambient,upstream):
    installed={};collections={}
    for tag,exe in cp.items():
        checked("cp"+tag+"-original-wheel",["uv","pip","install","--python",exe,"--no-deps","--no-index",wheel],ambient,env)
        checked("cp"+tag+"-dependency-check",["uv","pip","check","--python",exe],ambient,env)
        code=("import tomli,importlib.metadata as m,sys,json;"
              "print(json.dumps(dict(cp=list(sys.version_info[:3]),file=tomli.__file__,"
              "version=tomli.__version__,metadata=m.version('tomli'))))")
        obj=json.loads(checked("cp"+tag+"-actual-wheel-identity",[exe,"-IB","-c",code],ambient,env).stdout)
        assert obj["cp"]==([3,9,25] if tag=="39" else [3,12,13]) and obj["version"]==obj["metadata"]==VERSION,obj
        site=Path(obj["file"]).resolve().parent
        venv=Path(exe).parent.parent
        assert site.name=="tomli" and site.is_relative_to(venv)
        installed[tag]=(site,venv)
        collections[tag]=oracle_collection(exe,tag,upstream)
        # 原版unittest测试目录：不发现benchmark/profiler目录，不改原测试或其期望。
        test=checked("cp"+tag+"-original-unittest",
                     [exe,"-B","-m","unittest","discover","-s","tests","-t",".","-v"],
                     upstream,env,timeout=600)
        assert re.search(rb"Ran [1-9][0-9]* tests?",test.stderr),test.stderr
        assert re.search(rb"(?m)^OK(?:\s|$)",test.stderr),test.stderr
    assert collections["39"]==collections["312"],("unexpected original collection split",collections)
    return installed,collections["39"]

def remove_installed(installed,ambient):
    for tag,(site,venv) in installed.items():
        assert site.is_relative_to(venv)
        checked("cp"+tag+"-remove-original-wheel",["uv","pip","uninstall","--python",cp[tag],"tomli"],ambient,env)
        if site.exists():
            assert site.is_dir() and not any(site.iterdir())
            site.rmdir()
        assert not site.exists()
        p=run([cp[tag],"-IB","-c","import importlib.util; assert importlib.util.find_spec('tomli') is None"],ambient,env)
        assert p.returncode==0,(tag,p.stderr)

def cp_workload(group,driver,args,ambient):
    values={}
    for tag,exe in cp.items():
        # 实际公开文档API、固定原业务文件，原stdout/stderr/exit，不以测试期望归一化。
        p=checked("cp"+tag+"-"+group,[exe,"-IB",driver,*args],ambient,env,timeout=300)
        if group=="valid":
            assert p.stdout.count(b"\ninput ") + int(p.stdout.startswith(b"input "))==len(args)
            assert b"\nerror " not in p.stdout,(group,tag)
        elif group=="invalid":
            assert p.stdout.count(b"\nerror TOMLDecodeError ")==len(args),(group,tag)
        values[tag]=triple(p)
    print("TOMLI_CP_VERSION_RAW_EQUAL",group,values["39"]==values["312"],flush=True)
    return values

def matches(group,label,result,oracles):
    equal={tag:result==oracles[group][tag] for tag in ("39","312")}
    print("TOMLI_RAW_COMPARE",group,label,equal,"cp_versions_identical",oracles[group]["39"]==oracles[group]["312"],flush=True)
    if not any(equal.values()):
        print("TOMLI_FIRST_OBSERVED_RUNTIME_DIFFERENCE",group,label,flush=True)
    return any(equal.values())

def materialize(root,package,driver):
    root.mkdir()
    pkg=root/"wheel-source";pkg.mkdir()
    for name,data in package.items():
        path=pkg/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    entry=root/"entry.py"
    shutil.copyfile(driver,entry)
    assert entry.read_bytes()==driver.read_bytes()
    def unchanged():
        assert entry.read_bytes()==driver.read_bytes()
        assert all((pkg/name).read_bytes()==data for name,data in package.items())
    unchanged()
    return entry,pkg,unchanged

def physical(work,kind,package,driver,groups,oracles,inputs,hashes,ambient):
    source=work/(kind+"-native-source")
    entry,pkg,unchanged=materialize(source,package,driver)
    print("TOMLI_NATIVE_DRIVER_SOURCE",kind,digest(entry),flush=True)
    jits={};targeted=[];jit_success=True
    for group,args in groups.items():
        targeted.append(group)
        procs=[raw("jit-"+group+"-pic"+pic,run([CLI,"--native","run",entry,"-I",pkg,"--",*args],
                   ambient,dict(env,RYUPY_PIC=pic),timeout=400)) for pic in ("0","1")]
        isstatic=[static("jit-"+group+"-pic"+pic,p,source) for pic,p in zip(("0","1"),procs)]
        if any(isstatic):
            assert all(isstatic),("unexpected PIC compile discrepancy",group,isstatic)
            jit_success=False
            break
        assert triple(procs[0])==triple(procs[1]),("unexpected PIC discrepancy",group)
        jits[group]=triple(procs[0])
        if not matches(group,"jit",jits[group],oracles):
            jit_success=False
            break
    unchanged()
    dest=source/"out"
    build=raw("build-"+kind,run([CLI,"--native","build",entry,"-I",pkg,"--onefile","-o",dest],
                               ambient,env,timeout=1000))
    unchanged()
    assert all(digest(inputs/name)==expected for name,expected in hashes.items())
    if build.returncode:
        assert static("build-"+kind,build,dest),("unexpected AOT infrastructure failure",kind)
        shutil.rmtree(source)
        return False
    dist=dest/"entry.dist";bundle=dest/"entry.onefile"
    proof=provenance(dest,dist/"entry",RUNTIME_SHA,kind,None)
    assert list(bundle.iterdir())==[bundle/"entry"]
    proof.update(payload(dist,bundle/"entry",source/"replay",env))
    print("TOMLI_ACTUAL_ILC_ONEFILE",kind,json.dumps(proof,sort_keys=True),flush=True)
    moved=work/(kind+" 新 位置");moved.mkdir()
    binary=(bundle/"entry").rename(moved/"entry")
    shutil.rmtree(source)
    assert not source.exists() and not UPSTREAM.exists() and list(moved.iterdir())==[binary]
    assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
    scratch=work/(kind+"-extract");scratch.mkdir()
    clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
    aot_success=True
    for group,args in groups.items():
        if group not in targeted:break
        native=raw("moved-"+group,run([binary,*args],ambient,clean,timeout=400))
        trace=work/("loader-"+group);trace.mkdir()
        replay=raw("moved-"+group+"-audit",run([binary,*args],ambient,
                   dict(clean,LD_DEBUG="files",LD_DEBUG_OUTPUT=str(trace/"open")),timeout=400))
        assert triple(native)==triple(replay)
        logs=sorted(trace.glob("open.*"));data=b"".join(p.read_bytes() for p in logs)
        assert data.count(b"transferring control:")==2
        for token in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr",b"libhostpolicy",b"libryupy_cpython"):
            assert token not in data.lower()
        print("TOMLI_LOADER",group,len(logs),hashlib.sha256(data).hexdigest(),flush=True)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        assert all(digest(inputs/name)==expected for name,expected in hashes.items())
        print("TOMLI_MOVED_JIT_RAW_EQUAL",group,jits.get(group)==triple(native),flush=True)
        if not matches(group,"moved",triple(native),oracles):
            aot_success=False
            break
    binary.unlink();moved.rmdir()
    return jit_success and aot_success and len(targeted)==len(groups)

with tempfile.TemporaryDirectory(prefix="tomli-original-",dir=os.environ["RUNNER_TEMP"]) as tmp:
    work=Path(tmp);archive=work/"archives";archive.mkdir()
    package,tracked=acquire(archive,UPSTREAM,OUT)
    inputs=work/"original-business-input";inputs.mkdir()
    shutil.copyfile(UPSTREAM/"pyproject.toml",inputs/"pyproject.toml")
    for name in tracked:
        if name.startswith("tests/data/") and name.endswith(".toml"):
            target=inputs/name.removeprefix("tests/data/")
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(UPSTREAM/name,target)
    hashes={str(p.relative_to(inputs)):digest(p) for p in inputs.rglob("*") if p.is_file()}
    assert hashes["pyproject.toml"]==tracked["pyproject.toml"]["sha256"]
    for key,sha in hashes.items():
        if key!="pyproject.toml":assert tracked["tests/data/"+key]["sha256"]==sha
    (OUT/"original-business-input-hashes.json").write_text(json.dumps(hashes,sort_keys=True,indent=2))
    ambient=work/"ambient";ambient.mkdir()
    installed,collection=install_oracles(archive/WHEEL,ambient,UPSTREAM)
    for group in ("valid","invalid"):
        all_tracked={key for key in hashes if key.startswith(group+"/")}
        listed=set(collection[group])|set(collection["missing" if group=="valid" else "nonutf8"])
        assert all_tracked==listed,(group,all_tracked-listed,listed-all_tracked)
    # 原始测试数据完整计数决定本次真实语料，而非根据原生结果挑文件。
    load_group={"load":[str(inputs/"pyproject.toml")]}
    corpus_groups={g:[str(inputs/name) for name in collection[g]] for g in ("valid","invalid")}
    assert all(len(args) and sum(len(os.fsencode(arg))+1 for arg in args)<1000000 for args in corpus_groups.values())
    load_driver=H/"load_original.py"
    corpus_driver=H/"corpus_original.py"
    load_oracle={g:cp_workload(g,load_driver,args,ambient) for g,args in load_group.items()}
    corpus_oracle={g:cp_workload(g,corpus_driver,args,ambient) for g,args in corpus_groups.items()}
    _,end_tracked=tree(UPSTREAM)
    assert end_tracked==tracked
    remove_installed(installed,ambient)
    shutil.rmtree(UPSTREAM);shutil.rmtree(archive)
    assert not UPSTREAM.exists() and not archive.exists()
    # 保留精确已审计wheel源码字节仅在测试进程内存，用后续需要时建立新独占编译源；
    # 每个物理程序启动前实际删除其唯一编译源树，不存在其它原包文件。
    if not physical(work,"original-config",package,load_driver,load_group,load_oracle,inputs,hashes,ambient):
        print("TOMLI_DEPTH_STOP_AT_ORIGINAL_FILE_LOAD",flush=True)
    else:
        print("TOMLI_ORIGINAL_FILE_LOAD_ACTUAL_PHYSICAL_PASS",flush=True)
        if physical(work,"original-corpus",package,corpus_driver,corpus_groups,corpus_oracle,inputs,hashes,ambient):
            print("TOMLI_ORIGINAL_CORPUS_ACTUAL_PHYSICAL_PASS",len(collection["valid"]),len(collection["invalid"]),flush=True)
        else:
            print("TOMLI_DEPTH_STOP_AT_ORIGINAL_CORPUS",flush=True)
print("TOMLI_FIXED20_UNCHANGED_DIAGNOSTIC_ONLY",flush=True)
