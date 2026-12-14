"""Runtime-only positional dispatch qualification. No shipping edits, no provider."""
from pathlib import Path
import hashlib, json, os, re, resource, shutil, statistics, subprocess, sys, tempfile, time, traceback
REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
PATH="runtime/RyuPy.Runtime/PyPic.cs"
BEFORE="a66bffeab59d6f5b2cd78c391e8653661ea205f735207d030ab5b96ea9a28caf"
AFTER="f50ee70b00a6da37d713a1dbea6e5c33f53f6093bdfcd61684ace78965becb50"
WORKLOADS={"closures":"dfa11e457e1afce3dcc5e828e3e5ac06d42a1b46","decorators":"52d54f24e9997e55df68a7032c0fb630280c8ae9","calls":"1a11cdffb27513b7893df237af178e9ebd1b77fe","oop":"e0df3b698260a547191402f48bd6f427971f2d20","records":"0de058709a1531eb6ab56a498aa5cf3b62c75a0f"}
SEMANTIC=r'''def use0(f):
    return f()
def use1(f,x):
    return f(x)
def use2(f):
    return f(2,3)
def use3(f):
    return f(2,3,4)
def use4(f):
    return f(2,3,4,5)
def add(a=11,b=0,c=0,d=0):
    return a+b+c+d
def mul(a):
    return a*5
def replace(self,x):
    return x+30
class Box:
    def action(self,x):
        return x+20
    def __call__(self,x):
        return x+40
def recurse(x):
    if x==0:
        return 1
    y=use1(recurse,x-1)
    return y+x
def fail(x):
    raise ValueError("recur")
def recover(x):
    try:
        use1(fail,x+1)
    except ValueError:
        return x
    return -1
print("arity",use0(add),use1(add,9),use2(add),use3(add),use4(add))
b=use0(Box)
saved=b.action
print("old",use1(saved,7),use1(b,7),use1(add,7),use1(mul,7))
Box.action=replace
print("late",use1(saved,7),use1(b.action,7),use1(b,7))
print("reentry",use1(recurse,8),use1(recover,23))
print("fallback",use1(len,[4,5]))
try:
    use1(4,3)
except TypeError:
    print("not callable")
try:
    use2(mul)
except TypeError:
    print("wrong arity")
print("done",use1(mul,9))
'''
FAST=r'''        // 按当前可调用对象的实际类型分派；无需再次遍历引用身份表。仅普通位置调用。
        return callable switch
        {
            PyFunction fn => fn.Invoke(args, EmptyNames, PyOps.EmptyArray()),
            PyBoundMethod bound => bound.Invoke(args, EmptyNames, PyOps.EmptyArray()),
            PyClass cls => cls.Invoke(args, EmptyNames, PyOps.EmptyArray()),
            _ => PyOps.CallValue(callable, args, PyOps.EmptyArray(), PyOps.EmptyArray()),
        };'''
HOST=r'''using System.Runtime.CompilerServices;
using RyuPy.Runtime;
internal static class Program {
    static void Check(bool b){ if(!b) throw new InvalidOperationException(); }
    static PyFunction F(PyCall body) => new("call",PySignature.Create("call",["self"],["pos"],["0"]),body,[],false);
    [MethodImpl(MethodImplOptions.NoInlining)]
    static WeakReference Put(PyWeakKeyDictionary map,int n) {
        var cls=new PyClass("Key");
        var key=new PyInstance(cls);
        PyOps.SetItem(map,key,73L);
        var bound=new PyBoundMethod(cls,key,F((_,a,n,v)=>a.Length));
        int site=107+n;
        var result=n switch {
          0=>PyPic.CallValue0(site,bound), 1=>PyPic.CallValue1(site,bound,0L),
          2=>PyPic.CallValue2(site,bound,0L,1L), 3=>PyPic.CallValue3(site,bound,0L,1L,2L),
          _=>PyPic.CallValue(site,bound,[0L,1L,2L,3L],[],[]) };
        Check((int)result! == (n+1));
        return new(key);
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Collect() { GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect(); }
    static void CheckLifetime(int n,bool rooted) {
        var map=new PyWeakKeyDictionary();
        var key=Put(map,n);
        Collect();
        Console.WriteLine($"arity={n} live={key.IsAlive} count={PyOps.Len(map)}");
        Check(key.IsAlive==rooted && PyOps.Len(map)==(rooted?1:0));
        for(int i=0;i<4;i++) {
            var f=F((_,a,n,v)=>0L);
            switch(n) {
               case 0: PyPic.CallValue0(107,f); break;
               case 1: PyPic.CallValue1(108,f,0L); break;
               case 2: PyPic.CallValue2(109,f,0L,1L); break;
               case 3: PyPic.CallValue3(110,f,0L,1L,2L); break;
               default: PyPic.CallValue(111,f,[0L,1L,2L,3L],[],[]); break;
            }
        }
        Collect();
        Check(!key.IsAlive && PyOps.Len(map)==0);
        GC.KeepAlive(map);
    }
    static void Main(string[] args) {
        bool active=Environment.GetEnvironmentVariable("RYUPY_PIC")!="0";
        for(int n=0;n<=4;n++) CheckLifetime(n,active && (n==4 || args[0]=="old"));
        var cls=new PyClass("Owner");
        var key=new PyInstance(cls);
        var f=F((me,a,n,v)=>me.Name);
        cls.SetAttr("m",f);
        var saved=PyObject.GetAttr(key,"m");
        Check((string)PyPic.CallValue0(137,saved)! == "call");
        PyObject.SetAttr(f,"__name__","changed");
        cls.SetAttr("m",F((_,a,n,v)=>"replacement"));
        Check((string)PyPic.CallValue0(137,saved)! == "changed");
        Check((string)PyPic.CallValue0(137,PyObject.GetAttr(key,"m"))! == "replacement");
        var inner=F((_,a,n,v)=>a[0]);
        var outer=F((_,a,n,v)=>{
            var a0=a[0];
            Check((long)PyPic.CallValue1(138,inner,22L)! == 22L);
            Console.WriteLine($"raw before={a0} after={a[0]}");
            return a0;
        });
        Check((long)PyPic.CallValue1(138,outer,11L)! == 11L);
        var fail=F((_,a,n,v)=>throw new PyTypeError("failure"));
        foreach(var site in new[]{-1,0,63,64,4095,4096}) {
            try {PyPic.CallValue1(site,fail,0L);Check(false);}catch(PyTypeError){}
            Check((long)PyPic.CallValue1(site,inner,5L)! == 5L);
        }
        Console.WriteLine("metadata,reentry,error,bounds=ok");
    }
}
'''
PROJ='<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><Nullable>enable</Nullable><ImplicitUsings>enable</ImplicitUsings><AssemblyName>RyuPy.Runtime.Tests</AssemblyName></PropertyGroup><ItemGroup><Reference Include="RyuPy.Runtime"><HintPath>RyuPy.Runtime.dll</HintPath></Reference></ItemGroup></Project>'
COUNTERS=r'''    // Test-only counters: single-thread process, never used for timing.
    private static class PosCounts
    {
        internal static readonly long[] Counts = new long[16];
        static PosCounts()
        {
            var dest = Environment.GetEnvironmentVariable("POSITIONAL_RECEIPT");
            if (dest is null) throw new InvalidOperationException();
            AppDomain.CurrentDomain.ProcessExit += (_, _) =>
            {
                long bytes = GC.GetTotalAllocatedBytes(true);
                System.IO.File.WriteAllText(dest, string.Join(",",Counts)+","+bytes);
            };
        }
    }
'''
FIELDS="arity0 arity1 arity2 arity3 other function bound class slots function_hits class_hits bound_hits writes fallback general general4 allocated".split()

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()

def save():
    (OUT/"summary.json").write_text(json.dumps(report,indent=2))
    print(report["stage"],report["status"],flush=True)

def apply():
    p=Path(PATH)
    assert not p.is_symlink() and sha(p)==BEFORE
    s=p.read_text()
    a=s.index("        int baseIndex",s.index("private static object? CallValueFast("))
    b=s.index("        return result;",a)+len("        return result;")
    p.write_text(s[:a]+FAST+s[b:])
    assert sha(p)==AFTER
    (OUT/"candidate.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff","--",PATH]))

def instrument(s,arm):
    # Deliberately diagnostic-only. Not present in either timed assembly.
    start=s.index("    private static object? CallValueFast(")
    end=s.index("\n    }",start)
    part=s[start:end]
    def add(key,repl):
        nonlocal part
        assert part.count(key)==1,key
        part=part.replace(key,repl)
    add("        if (!Enabled", "        PosCounts.Counts[args.Length]++;\n        if (!Enabled")
    add("            return PyOps.CallValue", "            PosCounts.Counts[13]++;\n            return PyOps.CallValue")
    add("        int baseIndex" if arm=="old" else "        return callable switch",
        "        PosCounts.Counts[4+KindOfCallable(callable)]++;\n"+("        int baseIndex" if arm=="old" else "        return callable switch"))
    if arm=="old":
        for marker,k in [("            ref CallEntry",8),("                return ((PyFunction)",9),("                return ((PyClass)",10),("            break;",11),("            int slot =",12)]:
            add(marker," "* (len(marker)-len(marker.lstrip()))+f"PosCounts.Counts[{k}]++;\n"+marker)
    s=s[:start]+COUNTERS+part+s[end:]
    marker="        if (!Enabled || (uint)site >= MaxSites || PyOps.NeedsFlatten(rawArgs, rawNames))"
    assert s.count(marker)==1
    return s.replace(marker,"        PosCounts.Counts[14]++; if(rawArgs.Length>=4) PosCounts.Counts[15]++;\n"+marker)

def dotnet(src,out,log):
    with log.open("wb") as f:
        subprocess.run(["dotnet","build",src,"-c","Release","-o",out,"-p:NuGetAudit=false","-p:UseSharedCompilation=false"],stdout=f,stderr=subprocess.STDOUT,timeout=420,check=True)
    return out/"RyuPy.Runtime.dll"

def bundle(arm):
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert target.exists()==(arm=='trial')
    cargo=["cargo","build","--locked","-p","ryupy-cli","--target-dir",str(target),"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save()
    log=OUT/(arm+"-cargo.jsonl")
    with log.open("wb") as stream:
        subprocess.run(cargo,stdout=stream,check=True,timeout=1800)
    rows=[json.loads(x) for x in log.read_text().splitlines()]
    assert rows[-1]["reason"]=="build-finished" and rows[-1]["success"]
    [clirow]=[r for r in rows if r.get("executable") and r["target"]["name"]=="ryupy"]
    cli=Path(clirow["executable"]).resolve(strict=True)
    assert cli==target/"debug/ryupy"
    [driver]=[r for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]=="ryupy_driver"]
    for key,row in [("cli",clirow),("driver",driver)]:
        report[key+"_features"]=row["features"]
        assert row["features"]==[],row["features"]
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/(arm+"-"+payload.name))
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyModules\x00" in blob and b"ImportStar\x00" in blob
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=hashlib.sha256(blob).hexdigest(),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    assert git("rev-parse","HEAD")==REV and git("status","--porcelain")==("M "+PATH if arm=="trial" else "")
    report[arm]={k:report[k] for k in ("cli_sha256","runtime_sha256","runtime_payload_sha256","cargo_log_sha256","cli_features","driver_features")}
    if arm=="trial":
        assert report["runtime_sha256"]!=report["old"]["runtime_sha256"]
        assert report["cli_sha256"]!=report["old"]["cli_sha256"]
    assert b"PosCounts" not in blob
    save()
    return dll


def oracles():
    names={}
    for name in ["semantic",*WORKLOADS]:
        src=OUT/(name+".source")
        if name=="semantic":src.write_text(SEMANTIC)
        else:
            p=ROOT/"tests/benchmarks"/(name+".py")
            assert git("hash-object",str(p))==WORKLOADS[name]
            shutil.copyfile(p,src)
        for label,p in [("cp12",sys.executable),("cp13",os.environ["CP13"])]:
            r=subprocess.run([p,"-ISB",src],cwd=OUT,capture_output=True,timeout=60)
            (OUT/(name+"."+label+".stdout")).write_bytes(r.stdout)
            (OUT/(name+"."+label+".stderr")).write_bytes(r.stderr)
            assert not r.returncode and not r.stderr and r.stdout and r.stdout==(OUT/(name+".cp12.stdout")).read_bytes(),r
        names[name]=dict(source=sha(src),stdout=sha(OUT/(name+".cp12.stdout")))
    return names

def runapp(path,key,name,extra=None):
    expected=(OUT/(name+".cp12.stdout")).read_bytes()
    receipt=OUT/key
    receipt.mkdir()
    env=dict(PATH="",DOTNET_ROOT=os.environ["DOTNET_ROOT"],PYTHONHOME="/absent",PYTHONPATH="/absent",
             LC_ALL="C.UTF-8",TMPDIR=str(empty),HOME=str(empty),**(extra or {}))
    p=subprocess.run([path],cwd=empty,capture_output=True,env=env,timeout=90)
    (receipt/"stdout").write_bytes(p.stdout)
    (receipt/"stderr").write_bytes(p.stderr)
    assert p.returncode==0 and p.stdout==expected and not p.stderr,(key,p.returncode,p.stdout[:250],p.stderr[:500])

def evidence(arm,dll):
    folder=WORK/("host-"+arm)
    folder.mkdir()
    (folder/"Host.csproj").write_text(PROJ)
    (folder/"Program.cs").write_text(HOST)
    shutil.copyfile(dll,folder/"RyuPy.Runtime.dll")
    host=folder/"host"
    assert sha(dotnet(folder/"Host.csproj",host,OUT/(arm+"-host.log")))==sha(dll)
    for pic in ["0","1"]:
        log=OUT/(arm+"-weak"+pic+".txt")
        with log.open("wb") as f:
            subprocess.run(["dotnet",host/"RyuPy.Runtime.Tests.dll",arm],stdout=f,stderr=subprocess.STDOUT,
                           env={**os.environ,"RYUPY_PIC":pic},timeout=60,check=True)
        assert "raw before=11 after=22" in log.read_text()
    diag=WORK/("diag-"+arm)
    root=ROOT/"runtime/RyuPy.Runtime"
    shutil.copytree(root,diag,ignore=shutil.ignore_patterns("bin","obj"))
    base=Path(PATH)
    src=diag/base.name
    assert sha(src)==sha(base)
    src.write_text(instrument(src.read_text(),arm))
    stats=dotnet(diag/"RyuPy.Runtime.csproj",WORK/("stats-"+arm),OUT/(arm+"-probe.log"))
    assert b"PosCounts" in stats.read_bytes() and sha(stats)!=sha(dll)
    report[arm].update(counter_source=sha(src),counter_dll=sha(stats))
    return stats

def frozen(folder):
    return {str(p.relative_to(folder)):sha(p) for p in sorted(folder.rglob("*")) if p.is_file()}

def products(arm,dll,stats):
    for name in report["inputs"]:
        tag=arm+"-"+name
        report["stage"]=tag
        save()
        dest=WORK/("原件 "+tag)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            main=d/"entry.py"
            shutil.copyfile(OUT/(name+".source"),main)
            assert sha(main)==report["inputs"][name]["source"]
            out=d/"out"
            p=subprocess.run([cli,"--native","build",main,"-o",out],cwd=d,capture_output=True,timeout=300)
            (OUT/(tag+".build.stdout")).write_bytes(p.stdout)
            (OUT/(tag+".build.stderr")).write_bytes(p.stderr)
            assert not p.returncode and sha(cli)==report[arm]["cli_sha256"],p.stderr[-600:]
            lay=built_product(p.stderr,out,"entry","jit")
            assert sha(lay.data/"RyuPy.Runtime.dll")==sha(dll)==report[arm]["runtime_sha256"]
            for q in lay.root.rglob("*"):
                assert not q.is_symlink() and q.suffix.lower() not in (".py",".pyc") and "python" not in q.name.lower()
            shutil.move(lay.root,dest)
        assert not d.exists()
        shipped=frozen(dest)
        shutil.copyfile(dest/"internal/entry.dll",OUT/(tag+".entry.dll"))
        row=report["cases"][tag]=dict(shipped=shipped)
        runapp(dest/"entry",tag+"-ship",name)
        if arm=="trial":
            # Primary comparison fixes the business PE, apphost, manifests and all dependencies.
            paired=WORK/("配对 "+tag)
            shutil.copytree(WORK/("原件 old-"+name),paired)
            shutil.copyfile(dll,paired/"internal/RyuPy.Runtime.dll")
            dest=paired
        fixed=frozen(dest)
        assert {**report["cases"]["old-"+name]["shipped"],"internal/RyuPy.Runtime.dll":sha(dll)}==fixed
        assert "internal/entry.dll" in fixed and "entry" in fixed
        row["fixed"]=fixed
        executables[tag]=dest/"entry"
        runapp(dest/"entry",tag+"-pic0",name,{"RYUPY_PIC":"0"})
        runapp(dest/"entry",tag+"-pic1",name,{"RYUPY_PIC":"1"})
        loader=OUT/(tag+"-loader")
        runapp(dest/"entry",tag+"-loader-run",name,{"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(loader)})
        trace=b"".join(p.read_bytes() for p in OUT.glob(loader.name+".*"))
        assert b"transferring control:" in trace and b"libcoreclr" in trace
        assert all(k not in trace.lower() for k in [b"libpython",b"ryupy.cpython",b"cpython-provider"])
        assert frozen(dest)==fixed
        probe=WORK/("统计 "+tag)
        shutil.copytree(dest,probe)
        shutil.copyfile(stats,probe/"internal/RyuPy.Runtime.dll")
        assert frozen(probe)=={**fixed,"internal/RyuPy.Runtime.dll":sha(stats)}
        counts=OUT/(tag+".counts")
        runapp(probe/"entry",tag+"-counter",name,{"POSITIONAL_RECEIPT":str(counts)})
        values=list(map(int,counts.read_text().split(","))) if counts.exists() else [0]*len(FIELDS)
        row["counts"]=dict(zip(FIELDS,values,strict=True))
        row["counter_fired"]=counts.exists()
        save()

def measure(name,arm,index):
    tag=arm+"-"+name
    exe=executables[tag]
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    clean=dict(PATH="",LC_ALL="C.UTF-8",DOTNET_ROOT=os.environ["DOTNET_ROOT"],HOME=str(empty),TMPDIR=str(empty),
               PYTHONHOME="/absent",PYTHONPATH="/absent")
    start=time.perf_counter_ns()
    p=subprocess.run([exe],cwd=empty,env=clean,capture_output=True,timeout=90)
    elapsed=time.perf_counter_ns()-start
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    assert not p.returncode and not p.stderr and p.stdout==(OUT/(name+".cp12.stdout")).read_bytes()
    receipt=dict(index=index,arm=arm,wall=elapsed/1e6,out=hashlib.sha256(p.stdout).hexdigest(),exit=p.returncode,cpu=1000*((after.ru_utime-before.ru_utime)+(after.ru_stime-before.ru_stime)))

    with (OUT/"timed.jsonl").open("a") as f: print(json.dumps(dict(name=name,**receipt)),file=f)
    return receipt

def qualify():
    eligible=[]
    for name in report["inputs"]:
        old,trial=[report["cases"][arm+"-"+name]["counts"] for arm in ("old","trial")]
        assert all(old[k]==trial[k] for k in FIELDS[:8]+FIELDS[13:16]),(name,old,trial)
        assert sum(old[k] for k in FIELDS[:4])==sum(old[k] for k in FIELDS[4:8])+old["fallback"]
        assert not any(trial[k] for k in FIELDS[8:13])
        count=sum(old[k] for k in FIELDS[4:8])
        assert count<=old["slots"]<=count*4
        if name=="semantic":
            assert all(old[k]>0 for k in FIELDS[:8]+["general4"]),old
        elif count>=100000: eligible.append(name)
    report["eligible"]=eligible
    assert len(eligible)>=2,eligible
    save()
    return eligible[:2]

def screen(name):
    median=statistics.median
    table=report["screens"][name]=dict(verdict="unverified")
    rows=table["aa"]=[measure(name,"old",i) for i in range(6)]
    def baseline(k):
        xs=[q[k] for q in rows]
        return max(xs)/min(xs)<=1.15 and abs(median(xs[:3])/median(xs[3:])-1)<=0.05
    if not all(map(baseline,("wall","cpu"))):
        table["verdict"]="no-result-aa-drift"
        return
    pairs=table["runs"]=[]
    for i,a in enumerate("ABBA"+"BAAB"+"BAAB"+"ABBA"):
        pairs.append(measure(name,"old" if a=="A" else "trial",i))
    stable=True
    for k in ["wall","cpu"]:
        ratios=[(a[k]/b[k] if a["arm"]=="trial" else b[k]/a[k]) for a,b in zip(pairs[::2],pairs[1::2])]
        table[k]=dict(all_ratios=ratios,median=median(ratios),
                      ab=median([r for r,a in zip(ratios,pairs[::2]) if a["arm"]=="old"]),
                      ba=median([r for r,a in zip(ratios,pairs[::2]) if a["arm"]=="trial"]))
        m=table[k]
        stable &= m["median"]<=0.95 and max(m["ab"],m["ba"])<1 and sum(r<1 for r in ratios)>=7
    table["verdict"]="provisional-only" if stable else "no-consistent-benefit"

WEAK=r'''import weakref,gc
class Owner:
    def m(self,*args):
        return len(args)
def make(map,n):
    key=Owner()
    map[key]=73
    f=key.m
    assert f(*range(n))==n
    return f
for n in range(5):
    d=weakref.WeakKeyDictionary()
    m=make(d,n)
    gc.collect()
    assert len(d)==1
    del m
    gc.collect()
    assert len(d)==0
    print(n,"held=1 released=0")
'''
def run():
    assert ROOT==Path.cwd() and git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    assert all(k not in os.environ for k in ("RYUPY_RUNTIME_DIR","RYUPY_PIC","POSITIONAL_RECEIPT"))
    assert git("rev-parse","HEAD^{tree}")=="4a05de4739eb8d2a52eb5bf713fd090f059b1d5e"
    assert sha(PATH)==BEFORE
    report.update(tree=git("rev-parse","HEAD^{tree}"),carrier=os.environ["GITHUB_SHA"],gate=sha(__file__))
    for name in ("cargo","rustc","dotnet","uv"):
        tool=Path(shutil.which(name)).resolve(strict=True)
        report["tools"][name]=dict(sha256=sha(tool),version=subprocess.check_output([name,"--version"],text=True).strip())
    assert report["tools"]["dotnet"]["version"]=="10.0.403"
    assert report["tools"]["rustc"]["version"].startswith("rustc 1.99.1 ")
    assert report["tools"]["uv"]["version"].startswith("uv 0.13.4")
    for label,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
        assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
        weak=subprocess.run([python,"-ISB","-c",WEAK],cwd=empty,capture_output=True,timeout=30,check=True)
        (OUT/(label+".weak")).write_bytes(weak.stdout)
        assert not weak.stderr and weak.stdout==(OUT/"cp12.weak").read_bytes()
    report["inputs"]=oracles()
    for arm in ["old","trial"]:
        report["stage"]=arm+"-build"
        save()
        if arm=="trial": apply()
        dll=bundle(arm)
        report["stage"]=arm+"-host"
        save()
        stats=evidence(arm,dll)
        products(arm,dll,stats)
    assert sha(PATH)==AFTER and git("status","--porcelain")=="M "+PATH
    report["stage"]="qualification"
    save()
    for name in qualify():
        report["stage"]="jit-screen-"+name
        save()
        screen(name)
        save()
    for tag,p in executables.items():assert frozen(p.parent)==report["cases"][tag]["fixed"]
    report.update(stage="done",status="diagnostic-only",consistent=all(x["verdict"]=="provisional-only" for x in report["screens"].values()))

if __name__=="__main__":
    assert __debug__ and sys.version_info[:3]==(3,12,13)
    ROOT=Path.cwd()
    OUT=Path(sys.argv[1]).resolve()
    assert not OUT.is_relative_to(ROOT)
    OUT.mkdir()
    sys.path.insert(0,str(ROOT/"tests/cpython"))
    from support import built_product
    report=dict(status="pending",stage="inputs",base=REV,tools={},cases={},screens={},native_aot=False,
                raw_reentrancy="existing PyCall host scratch alias, both arms and PIC disabled; captured locals tested separately",
                gc="forced collection, diagnostic only; retained bound-method target depends on cache",
                allocation="counter processes only; approximate GC.GetTotalAllocatedBytes through ProcessExit",
                clock="whole relocated JIT child process; screen only, no promotion")
    executables={}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            WORK=Path(tmp)
            empty=WORK/"empty"
            empty.mkdir()
            run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-2300:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Positional call dispatch", report["status"],report["stage"],file=md)
            print("JIT only. Strong roots change, no raw reentry repair. Counters separate from clocks.",file=md)
            for k,v in report["cases"].items(): print("*",k,v.get("counts"),file=md)
            for k,v in report["screens"].items(): print("*",k,v["verdict"],file=md)

    if not report["consistent"]: sys.exit(2)
