"""Exact original benchmark input selection, actual builds, independent correctness/loader/statistics.
No timing qualification from this script. Own CI scratch only."""
import hashlib,json,os,pathlib,platform,re,shutil,subprocess as sp,sys,time
P=pathlib.Path
WORK=P(os.environ["WORKROOT"]); RECEIPT=WORK/"receipts"; HOME=P(os.environ["GITHUB_WORKSPACE"])
CP=P(sys.executable).resolve(); MODE=os.environ["BENCH_MODE"]; DOTNET=P(shutil.which("dotnet")).resolve()
PRODUCTS={"M":("f6a7c36ac3e10e6d30ab3719e22656e4348bea1a",HOME/"main"),"R":("33ffc0a78544e944ecb6ebf4aff9d3b8ea197113",HOME/"latest")}
ROOT=PRODUCTS["R"][1]
sys.path.insert(0,str(ROOT/"tests"))
from benchlib.suite import discover,parse_header
from benchlib.artifact import verified_managed,verified_native
from benchlib.measure import run_once
from manifest_verify import image_header
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def H(b):return hashlib.sha256(b).hexdigest()
def write(p,o):P(p).write_text(json.dumps(o,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
def read(p):return json.loads(P(p).read_text(encoding="utf-8"))
def git(root,*args):return sp.check_output(["git","-C",str(root),*args]).decode().strip()
def inventory(root):
    return {str(p.relative_to(root)):sha(p) for p in sorted(root.rglob("*")) if p.is_file()}
ENV={k:v for k,v in os.environ.items() if not k.startswith(("RYUPY_","DOTNET_EventPipe","LD_DEBUG","PYTHONPATH","PYTHONWARNINGS"))}
ENV.update(PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0",PYTHONIOENCODING="utf-8",PYTHONUTF8="1",DOTNET_ROOT=str(DOTNET.parent))
def run(cmd,cwd,env=ENV,timeout=180):
    return sp.run(list(map(str,cmd)),cwd=cwd,env=env,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
def raw(r,out,label):
    (out/(label+".stdout")).write_bytes(r.stdout);(out/(label+".stderr")).write_bytes(r.stderr)
    return {"exit":r.returncode,"stdout_B":len(r.stdout),"stdout_sha":H(r.stdout),"stderr_B":len(r.stderr),"stderr_sha":H(r.stderr)}
def setup():
    assert sys.platform=="linux" and platform.machine()=="x86_64"
    assert sp.check_output([str(CP),"-c","import platform;print(platform.python_version())"]).strip()==b"3.12.13"
    assert sp.check_output([str(DOTNET),"--version"],cwd=ROOT).strip()==b"10.0.404"
    RECEIPT.mkdir(exist_ok=True)
    identity={}
    for label,(commit,repo) in PRODUCTS.items():
        assert git(repo,"rev-parse","HEAD")==commit
        tree=git(repo,"rev-parse","HEAD^{tree}")
        if label=="R":assert tree=="6cdbd30b679bfd28502814a609cf1ec1db1a1057"
        assert not git(repo,"status","--porcelain","--untracked-files=no")
        cli=repo/"target/release/ryupy"
        cargo_payload,=list((repo/"target/release/build").glob("ryupy-driver-*/out/runtime_payload.rs"))
        decl,=[x for x in cargo_payload.read_text().splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
        runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
        assert runtime.is_file() and cli.is_file()
        identity[label]={"commit":commit,"tree":tree,"cli":str(cli),"cli_sha":sha(cli),"runtime_sha":sha(runtime),
                         "actual_build_payload":str(cargo_payload),"payload_sha":sha(cargo_payload),"runtime":str(runtime),
                         "bench_tree":git(repo,"rev-parse","HEAD:tests/benchmarks")}
    write(RECEIPT/"identity.json",identity|{"CP":{"version":"3.12.13","path":str(CP),"sha":sha(CP)},"sdk":"10.0.404","mode":MODE,
        "runner":platform.platform(),"cpu":next(x for x in P("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),
        "fixed_scope":"shared exact non-pending original sources, default only; no added dose, variants separately not tested"})
    all_benches={label:{b.name:b for b in discover(repo/"tests/benchmarks")} for label,(_,repo) in PRODUCTS.items()}
    names=list(all_benches["R"])+sorted(set(all_benches["M"])-set(all_benches["R"]))
    selected=[];table={}
    frozen=WORK/"frozen-cp";frozen.mkdir()
    for name in names:
        assert re.fullmatch(r"[A-Za-z0-9_]+",name),name
        a,b=[all_benches[x].get(name) for x in ("M","R")]
        hashes={k:sha(v.path) if v else None for k,v in (("M",a),("R",b))}
        info={"hashes":hashes,"pending":{k:v.pending if v else None for k,v in (("M",a),("R",b))},
              "category":b.category if b else a.category,"variants":{k:[v.label for v in q.variants] if q else [] for k,q in (("M",a),("R",b))}}
        if a and b and not a.pending and not b.pending and hashes["M"]==hashes["R"]:
            dst=frozen/(name+".py");shutil.copyfile(b.path,dst);assert sha(dst)==hashes["M"]
            info["status"]="shared-original";selected.append(name)
        else:info["status"]="source-diff-or-pending-or-absent"
        table[name]=info
    write(RECEIPT/"input-inventory.json",table)
    (WORK/"cases.txt").write_text("\n".join(selected)+"\n")
    print("BENCH_ORIGINAL_SCOPE",json.dumps({"common":selected,"total":len(names),"excluded":{k:v for k,v in table.items() if v["status"]!="shared-original"}},ensure_ascii=False),flush=True)
def prepare(name):
    case=WORK/"case";case.mkdir()
    out=RECEIPT/name;out.mkdir()
    frozen=WORK/"frozen-cp"/(name+".py")
    want=read(RECEIPT/"input-inventory.json")[name];assert sha(frozen)==want["hashes"]["M"]
    cwd=case/"cwd";cwd.mkdir(); cp_cmd=[str(CP),"-B",str(frozen)]
    r=run(cp_cmd,cwd);cp_receipt=raw(r,out,"oracle")
    plan={"name":name,"category":want["category"],"source_sha":sha(frozen),"oracle":cp_receipt,"arms":{},"commands":{"C":cp_cmd},"cwd":str(cwd)}
    if r.returncode!=0:
        plan["status"]="cpython-failed";write(out/"plan.json",plan);return
    expected=(r.returncode,r.stdout,r.stderr)
    (case/"input").mkdir()
    identities=read(RECEIPT/"identity.json")
    for label,(commit,repo) in PRODUCTS.items():
        arm={};plan["arms"][label]=arm
        inp=case/"input"/label;inp.mkdir();src=inp/(name+".py");shutil.copyfile(frozen,src)
        assert sha(src)==want["hashes"][label]
        dest=inp/"out"
        dest.mkdir();cli=P(identities[label]["cli"]);assert sha(cli)==identities[label]["cli_sha"]
        cmd=[cli,"build",src,"-o",dest]
        if MODE=="aot":cmd.append("--aot")
        cmd.append("--native")
        arm["command"]=list(map(str,cmd))
        try:
            t=time.monotonic_ns();r=run(cmd,repo,timeout=900);arm["build_ms"]=(time.monotonic_ns()-t)/1e6
            arm["build"]=raw(r,out,label+"-build")
            if r.returncode!=0:arm["status"]="build-failed";continue
            bench=parse_header(src)
            if MODE=="aot":
                exe=verified_native(dest,bench,r.stderr,mode="standalone");dist=exe.parent
                rsp,=dest.rglob("*.ilc.rsp")
                paths=[]
                for line in rsp.read_text(encoding="utf-8-sig").splitlines():
                    if line.strip().startswith("-r:"):
                        p=P(line.strip()[3:].strip('"'))
                        if p.name=="RyuPy.Runtime.dll":paths.append(p)
                runtime,=paths;assert (name+".dll").encode() in rsp.read_bytes()
                arm["ilc_rsp_sha"]=sha(rsp);(out/(label+"-ilc.rsp")).write_bytes(rsp.read_bytes())
                arm["entry_elf"]=True;image_header(exe,"linux-x64")
            else:
                exe=verified_managed(dest,name);dist=dest;runtime,=dist.rglob("RyuPy.Runtime.dll")
            assert sha(runtime)==identities[label]["runtime_sha"]
            arm["runtime_sha"]=sha(runtime);arm["entry_sha"]=sha(exe)
            assert not any(x.name=="cpython-provider.json" or x.name.lower().startswith(("libpython","ryupy.cpython")) for x in dist.rglob("*"))
            assert not any(x.suffix in (".py",".pyc",".pyd") for x in dist.rglob("*") if x.is_file())
            relocated=case/("moved "+label);shutil.copytree(dist,relocated)
            target=relocated/exe.relative_to(dist);assert sha(target)==arm["entry_sha"]
            arm["inventory"]=inventory(relocated)
            arm["dist_bytes"]=sum(x.stat().st_size for x in relocated.rglob("*") if x.is_file())
            plan["commands"][label]=[str(target)] if MODE=="aot" else [str(DOTNET),str(target)]
            arm["status"]="built"
        except Exception as e:
            arm["status"]="artifact-or-build-hold";arm["error"]=repr(e)
    shutil.rmtree(case/"input");assert not (case/"input").exists()
    for label,arm in plan["arms"].items():
        if arm.get("status")!="built":continue
        try:
            cmd=plan["commands"][label];r=run(cmd,cwd)
            arm["moved"]=raw(r,out,label+"-moved")
            if (r.returncode,r.stdout,r.stderr)!=expected:arm["status"]="moved-mismatch";continue
            tracebase=case/("ld-"+label);r=run(cmd,cwd,dict(ENV,LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(tracebase)))
            assert (r.returncode,r.stdout,r.stderr)==expected
            logs=list(case.glob(tracebase.name+".*"));assert logs and all(x.stat().st_size for x in logs)
            trace=b"\n".join(x.read_bytes() for x in logs)
            (out/(label+"-loader.txt")).write_bytes(trace)
            forbidden=rb"libpython|RyuPy[.]CPython"+(rb"|libcoreclr|libhostfxr" if MODE=="aot" else b"")
            assert not re.search(forbidden,trace,re.I)
            assert b"transferring control:" in trace
            arm["actual_loader_sha"]=H(trace);arm["source_inputs_removed"]=True
            # Independent instrumentation, not used for elapsed timing.
            stats=[]
            try:
                for k in range(3):
                    s=run_once(cmd,ENV,cwd,"RYUPY_STATS")
                    assert (s.exit_code,s.stdout,s.stderr)==expected and isinstance(s.stats,dict)
                    n=s.stats.get("alloc_bytes");assert isinstance(n,int) and n>=0
                    stats.append(s.stats)
                arm["instrumented_stats"]=stats
            except Exception as e:
                arm["stats_error"]=repr(e);arm["stats_partial_receipt"]=stats
            assert inventory(case/("moved "+label))==arm["inventory"]
            arm["status"]="semantic-ok"
        except Exception as e:
            arm["status"]="moved-loader-stats-hold";arm["error"]=repr(e)
    plan["status"]="semantic-ok" if all(x.get("status")=="semantic-ok" for x in plan["arms"].values()) else "hold"
    write(out/"plan.json",plan)
    print("BENCH_CASE_PREPARED",MODE,name,json.dumps({"status":plan["status"],"arms":{k:{a:b for a,b in v.items() if a not in ("inventory","instrumented_stats","command")} for k,v in plan["arms"].items()}},ensure_ascii=False),flush=True)
    if plan["status"]!="semantic-ok":return
    # 6-label Williams schedule, 12 blocks; each first-order transition & position equally represented.
    letters="CcMmRr";base=(0,1,5,2,4,3)
    orders=["".join(letters[(i+k)%6] for i in base) for k in range(6)]
    assert len(set((a,b) for seq in orders for a,b in zip(seq,seq[1:])))==30
    assert all(sorted(x)==sorted(letters) for x in zip(*orders))
    lines=[]
    for k in range(-1,12):
        for label in orders[k%6]:
            cmd=plan["commands"][label.upper()]
            lines.append("\t".join([str(k),label,*cmd]))
    (case/"schedule.tsv").write_text("\n".join(lines)+"\n",encoding="utf-8")
if __name__=="__main__":
    if sys.argv[1]=="setup":setup()
    else:prepare(sys.argv[1])
