"""原版 HTML 转换应用双 CPython/严格原生首墙诊断。仅真实控制台入口与原文件参数。"""
import hashlib,json,os,re,runpy,shutil,subprocess,sys,tempfile
from pathlib import Path

ROOT=Path.cwd()
H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT=sys.argv[1:]
CLI=str(Path(CLI).resolve())
OUT=Path(OUT);OUT.mkdir()
a=runpy.run_path(str(H/"archive.py"))
a_acquire,PINS,CASES,WHEEL,VERSION=(a[k] for k in ("acquire","PINS","CASES","WHEEL","VERSION"))
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_","UV_","PIP_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONDONTWRITEBYTECODE="1",UV_NO_CACHE="1")
# 保留venv解释器路径（不能解析其指向宿主管理解释器的符号链接）。
cp={"39":os.path.abspath(CP39),"312":os.path.abspath(CP312)}

def triple(p):
    return p.returncode,p.stdout,p.stderr

def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("HTML2TEXT_RAW",label,p.returncode,p.stdout,p.stderr,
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
        raise AssertionError("unverified physical product; no alternate decoder")
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[]
    for m in d["methods"]:
        for i in (m.get("body") or {}).get("instructions",[]):
            t=i.get("target",{})
            if t.get("owner")=="RyuPy.Runtime.PyModules" and t.get("name","").startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
    rows=json.loads(manifest.read_bytes())["modules"]
    assert regs and {"__main__","html2text","html2text.cli"}<={r["name"] for r in rows},(regs,rows)
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,modules=rows),indent=2))
    print("HTML2TEXT_ACTUAL_ENTRY_PE",label,digest(pe),"registered",regs,"modules",rows,flush=True)

provenance.__globals__["verify_register"]=records

def artifacts(path):
    return sorted(str(p.relative_to(path)) for p in path.rglob("*") if p.is_file() and
                  (p.suffix.lower()==".dll" or p.name.endswith(".ilc.rsp") or p.name=="entry"))

def diagnostic(label,p,where):
    first=re.search(rb"\[E\d+\] Error: [^\n]+",p.stderr)
    found=artifacts(where)
    if first:
        assert p.returncode!=0 and not found,(label,"static diagnostic after physical artifacts",found)
        print("HTML2TEXT_FIRST_STATIC_WALL",label,p.returncode,first.group(0),found,flush=True)
        return "static"
    print("HTML2TEXT_NO_STATIC_WALL",label,p.returncode,found,flush=True)
    return None

def oracle(work,src,wheel_archive,inputs,ambient):
    out={};installed={}
    tool_lock=H/"cp-test-lock.txt"
    for tag,exe in cp.items():
        checked("cp"+tag+"-install-test-tools",["uv","pip","install","--python",exe,"--no-deps",
                "--only-binary",":all:","--require-hashes","-r",tool_lock],ambient,env)
        checked("cp"+tag+"-install-original-wheel",["uv","pip","install","--python",exe,"--no-deps",
                "--no-index",wheel_archive],ambient,env)
        checked("cp"+tag+"-dependency-check",["uv","pip","check","--python",exe],ambient,env)
        code=("import html2text,importlib.metadata as m,sys,json;"
              "names=['html2text','pytest','iniconfig','packaging','pluggy','exceptiongroup','tomli'];"
              "print(json.dumps(dict(version=list(sys.version_info[:3]),file=html2text.__file__,"
              "package_version=list(html2text.__version__),"
              "distributions={n:m.version(n) for n in names})))")
        identity=json.loads(checked("cp"+tag+"-actual-installation",[exe,"-IB","-c",code],ambient,env).stdout)
        assert identity["version"]==([3,9,25] if tag=="39" else [3,12,13]),identity
        assert identity["package_version"]==[2025,4,15] and identity["distributions"]=={
            "html2text":VERSION,"pytest":"8.3.5","iniconfig":"2.0.0","packaging":"24.2",
            "pluggy":"1.5.0","exceptiongroup":"1.2.2","tomli":"2.0.2"},identity
        site=Path(identity["file"]).resolve().parent
        venv=Path(exe).parent.parent
        assert site.is_relative_to(venv) and site.name=="html2text"
        script=Path(exe).parent/"html2text"
        assert script.is_file() and not script.is_symlink()
        data=script.read_bytes()
        assert b"html2text.cli" in data and b"main" in data
        print("HTML2TEXT_ORIGINAL_INSTALLED_CONSOLE",tag,digest(script),len(data),flush=True)
        installed[tag]=(site,script,venv)
        # 真正上游完整 test_html2text.py，测试工具限定在 CP 环境。
        original_test=src/"test/test_html2text.py"
        test=checked("cp"+tag+"-original-pytest",
                     [exe,"-IB","-m","pytest","-q",original_test],
                     ambient,dict(env,PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"),timeout=600)
        assert re.search(rb"\b\d+ passed\b",test.stdout),(tag,test.stdout)
        for name,flags in CASES.items():
            args=[*flags,str(inputs/(name+".html"))]
            original=checked("cp"+tag+"-"+name+"-module",[exe,"-IB","-m","html2text",*args],ambient,env)
            console=checked("cp"+tag+"-"+name+"-console",[script,*args],ambient,env)
            expected=(src/"test"/(name+".md")).read_bytes()
            assert original.stdout.rstrip()==expected.rstrip(),(tag,name,original.stdout,expected)
            assert triple(original)==triple(console),(tag,name,"console/module differs")
            if tag=="39":
                out[name]=triple(original)
            else:
                assert out[name]==triple(original),(tag,name,"unexpected oracle version split")
    return out,installed

def remove_oracles(installed,ambient):
    """测试专用venv中的上游安装也删除，不让搬迁程序读取原包源码。"""
    for tag,(site,script,venv) in installed.items():
        exe=cp[tag]
        assert site.is_relative_to(venv) and script.is_relative_to(venv)
        checked("cp"+tag+"-remove-original-installation",
                ["uv","pip","uninstall","--python",exe,"html2text"],ambient,env)
        if site.exists():
            assert site.is_dir() and not any(site.iterdir()),(tag,site)
            site.rmdir()
        assert not site.exists() and not script.exists(),(tag,site,script)
        p=run([exe,"-IB","-c","import importlib.util; assert importlib.util.find_spec('html2text') is None"],ambient,env)
        assert p.returncode==0,(tag,p.stderr)

with tempfile.TemporaryDirectory(prefix="html2text-original-",dir=os.environ["RUNNER_TEMP"]) as t:
    work=Path(t);archive=work/"archives";archive.mkdir()
    src,wheel=a_acquire(archive)
    inputs=work/"original-business-input";inputs.mkdir()
    input_hashes={}
    for name in CASES:
        source=src/"test"/(name+".html")
        path=inputs/source.name
        shutil.copyfile(source,path)
        input_hashes[path.name]=digest(path)
    ambient=work/"ambient";ambient.mkdir()
    oracles,installed=oracle(work,src,archive/WHEEL,inputs,ambient)
    source=work/"native-source";source.mkdir()
    package=source/"pure-wheel";package.mkdir()
    shutil.copytree(wheel/"html2text",package/"html2text")
    # 安装器生成的真实 wheel console launcher 原字节复制；不写新入口、不改业务/参数。
    entry=source/"entry.py"
    original_script=installed["312"][1]
    shutil.copyfile(original_script,entry)
    assert entry.read_bytes()==original_script.read_bytes()
    entrysha=digest(entry)
    print("HTML2TEXT_NATIVE_ENTRY_FROM_INSTALLED_CONSOLE",entrysha,flush=True)
    for name,flags in CASES.items():
        args=[*flags,str(inputs/(name+".html"))]
        p=checked("cp312-"+name+"-native-entry-oracle",[cp["312"],"-IB",entry,*args],ambient,env)
        assert triple(p)==oracles[name],(name,"copied real console entry differs")
    # 删除CP安装、源档及已展开原包，仅保本轮要编译的同一份wheel源码与业务输入。
    remove_oracles(installed,ambient)
    shutil.rmtree(archive);assert not archive.exists()
    jits={}
    for name,flags in CASES.items():
        args=[*flags,str(inputs/(name+".html"))]
        procs=[raw("jit-"+name+"-pic"+pic,run([CLI,"--native","run",entry,"-I",package,"--",*args],ambient,
                   dict(env,RYUPY_PIC=pic),timeout=300)) for pic in ("0","1")]
        result=[diagnostic("jit-"+name+"-pic"+pic,p,source) for pic,p in zip(("0","1"),procs)]
        if any(x=="static" for x in result):
            assert result==["static","static"],(name,result)
            print("HTML2TEXT_JIT_NOT_SUPPORTED",name,"static",flush=True)
            break
        assert triple(procs[0])==triple(procs[1]),(name,"unexpected PIC discrepancy")
        jits[name]=triple(procs[0])
        equal=jits[name]==oracles[name]
        print("HTML2TEXT_JIT_CP_EXACT",name,equal,flush=True)
        if not equal:
            print("HTML2TEXT_JIT_FIRST_OBSERVED_RUNTIME_DIFFERENCE",name,flush=True)
            break
    dest=source/"out"
    build=raw("build",run([CLI,"--native","build",entry,"-I",package,"--onefile","-o",dest],ambient,env,timeout=1000))
    assert digest(entry)==entrysha
    assert {p.name:digest(p) for p in inputs.iterdir()}==input_hashes
    if build.returncode:
        assert diagnostic("build",build,dest)=="static",("unexpected compilation infrastructure failure",build.returncode)
        print("HTML2TEXT_DIAGNOSTIC_COMPLETE_AOT_STATIC_NO_ARTIFACT",flush=True)
    else:
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        proof=provenance(dest,dist/"entry",RUNTIME_SHA,"html2text",None)
        assert list(bundle.iterdir())==[bundle/"entry"]
        proof.update(payload(dist,bundle/"entry",source/"replay",env))
        print("HTML2TEXT_ACTUAL_ILC_ONEFILE",json.dumps(proof,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(source);assert not source.exists() and not archive.exists() and list(moved.iterdir())==[binary]
        assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
        scratch=work/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        for name,flags in CASES.items():
            args=[*flags,str(inputs/(name+".html"))]
            native=raw("moved-"+name,run([binary,*args],ambient,clean,timeout=300))
            # 两次loader交付审查使用同一次真实业务入口与原实参。
            root=work/("loader-"+name);root.mkdir()
            audit_args=[binary,*args]
            trace=root/"ld";trace.mkdir()
            replay=raw("moved-"+name+"-audit",run(audit_args,ambient,
                      dict(clean,LD_DEBUG="files",LD_DEBUG_OUTPUT=str(trace/"open")),timeout=300))
            assert triple(native)==triple(replay)
            logs=sorted(trace.glob("open.*"))
            data=b"".join(p.read_bytes() for p in logs)
            assert data.count(b"transferring control:")==2
            for token in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr",b"libhostpolicy",b"libryupy_cpython"):
                assert token not in data.lower()
            print("HTML2TEXT_LOADER",name,len(logs),hashlib.sha256(data).hexdigest(),flush=True)
            assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
            assert {p.name:digest(p) for p in inputs.iterdir()}==input_hashes
            equal=triple(native)==oracles[name]
            print("HTML2TEXT_MOVED_CP_EXACT",name,equal,"jit_exact",jits.get(name)==triple(native),flush=True)
            if not equal:
                print("HTML2TEXT_AOT_FIRST_OBSERVED_RUNTIME_DIFFERENCE",name,flush=True)
                break
        print("HTML2TEXT_DIAGNOSTIC_COMPLETE_NATIVE_AOT_PHYSICAL",flush=True)
print("HTML2TEXT_FIXED20_UNCHANGED_DIAGNOSTIC_ONLY",flush=True)
