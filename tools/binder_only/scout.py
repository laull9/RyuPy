"""One global binding change. No package-specific runtime or compiler routing. Linux directory-only."""
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import types
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("requires asserts")
ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
TEMP = Path(os.environ['RUNNER_TEMP'])
WORK, OUT = TEMP/'body-work', TEMP/'results'
PIN = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
PY = {'312':Path(sys.executable),'39':TEMP/'limit39/bin/python'}
TEST = "runtime/RyuPy.Runtime.Tests/BinderScratchTests.cs"
CS = "runtime/RyuPy.Runtime/PyCallable.cs"
OLD = "ab6917a77dde95072f002c2094895d16cdab86110bdfda9fffb1f1c4a4b5b1af"
NEW = "a97bd648ed4352d802de10ef79cd78fccae5a0a12b1b91e5e621a0eca3d4cbb0"
ENTRIES = {
    'sortedcontainers':('80e97651fc30814964599269ca202a626b6ed9d923d79de1c0e930f96138491a',
                       'd2d4fb2e49d5416a3500ed16822ffe3fd7b14f1736ee9d60a6745dcf3be85f45'),
    'tabulate':('00977b83256c2f95d931ac1699dd4f40bce89ad74eab89123e30092b0af378d0',
                '95db25d24eea531e43aa75dcb084c7422afa0364d4e46ad15c45de813d45cf95'),
}
INPUTS={
 'sortedcontainers':'5ff5f92ee463bdeefb2b0b8942b0d44aed13f39e7d61ca28c106c09e3b8ced31',
 'sortedcontainers.sorteddict':'cdae4b9c43593063c89ff25912bd12d2d0d77c4b3126c7c49da9e1ea52e54d93',
 'sortedcontainers.sortedlist':'af003574cf1c7b4f5e6f60cc8cb39f1e88a4842c7f45f9399ee13f352b1faf72',
 'sortedcontainers.sortedset':'e51236094246326d62837f9d85b3abcc397c68fa8378f92824f428ab444e4bb3',
 'tabulate':'5f7af0a28fcd713b830c97388675945fa8c4950b05b58f8d187c900a5752d57d',
 'tabulate.version':'4155698e74e8afddf29be4dbe98fd7b4bffaa6643732da0dcb743a234a3762a8',
}
ORDER=("AB","BA","BA","AB","AB","BA","BA","AB")
CLEAN=dict(PATH="",LC_ALL="C.UTF-8",NO_COLOR="1",COLUMNS="80",PYTHONHOME="/absent",PYTHONPATH="/absent")


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def once(s,a,b,n=1):
    assert s.count(a)==n, a
    return s.replace(a,b)


def change(s):
    s = once(s, '        int count = signature.Names.Length;\n        var bound = new object?[count];\n        var filled = new bool[count];','''        return BindGeneral(signature, args, kwNames, kwValues, defaults, state);
    }

    // 只有本次绑定内部的值类型工作区可以放在栈上。返回槽、*args 和 **kwargs 仍独立分配，
    // 不跨调用缓存签名、默认值或用户可持有的对象；超长签名保留堆回退。
    private static object?[] BindGeneral(PySignature signature, object?[] args, string[] kwNames,
        object?[] kwValues, object?[] defaults, PyFunctionDefaults? state)
    {
        int count = signature.Names.Length;
        var bound = new object?[count];
        const int StackSlots = 32;
        Span<bool> filled = count <= StackSlots ? stackalloc bool[count] : new bool[count];
        filled.Clear();''')
    s = once(s, '        var positionalSlots = new List<int>();','''        Span<int> positionalSlots = count <= StackSlots ? stackalloc int[count] : new int[count];
        int positionalCount = 0;''')
    s = once(s, 'positionalSlots.Add(i);','positionalSlots[positionalCount++] = i;')
    s = once(s, 'positionalSlots.Count','positionalCount',2)
    for name, typ in [('extraPositional','object?'),('positionalOnlyPassed','string'),('extraKeyword','(string Name, object? Value)'),('missingPositional','string'),('missingKeywordOnly','string')]:
        s = once(s, f'var {name} = new List<{typ}>();',f'List<{typ}>? {name} = null;')
        s = once(s, name+'.Add(',f'({name} ??= []).Add(')
        if typ == 'string':
            s = once(s, name+'.Count > 0',name+' is not null')
    s = once(s, 'new PyTuple([.. extraPositional]);','new PyTuple(extraPositional is null ? [] : [.. extraPositional]);')
    s = once(s, '''            foreach (var (name, value) in extraKeyword)
            {
                dict.Set(name, value);
            }''','''            if (extraKeyword is not null)
            {
                foreach (var (name, value) in extraKeyword)
                {
                    dict.Set(name, value);
                }
            }''')
    return s



b=types.ModuleType("locked_publish")
buildfile=ROOT/"tools/recipe_confirm/builds.py"
raw=buildfile.read_bytes()
assert hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()=="0aaffc2b122849c862c78a66031b5ee1775cf1da"
exec(compile(once(raw.decode(),"10.0.404","10.0.403",2),str(buildfile),"exec"),b.__dict__)
g=b.s3
import project_cost as cost


def run(cmd,env,cwd,inp=b""):
    r=subprocess.run(cmd,cwd=cwd,env=env,input=inp,capture_output=True,timeout=90)
    assert r.returncode==0 and not r.stderr,(str(cmd),r.returncode,r.stderr[-1300:])
    return r.stdout


def sources(root):
    return {p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file()}


def build():
    assert g.run.revision("HEAD")==PIN and g.run.REPO==ROOT
    assert not any(k.startswith("RYUPY_") for k in os.environ)
    assert all(run([p,"-IBS","-c","import sys;print(sys.implementation.name,sys.version.split()[0])"],
                   os.environ,WORK)==("cpython "+("3.12.13" if k=="312" else "3.9.25")+"\n").encode() for k,p in PY.items())
    for key,p in PY.items():
        (OUT/(key+".errors")).write_bytes(run([p,"-IBS",HERE/"oracle.py"],os.environ,WORK))
    oracle=OUT/"312.errors"
    assert oracle.read_bytes()==(OUT/"39.errors").read_bytes() and len(oracle.read_bytes().splitlines())==6
    rt={}
    initial=sources(WORK/'stock')
    assert initial[CS]==OLD and TEST not in initial
    test_names=[]
    for arm in "AB":
        src=WORK/arm
        shutil.copytree(WORK/'stock',src)
        shutil.copyfile(HERE/"controls.cs.txt",src/TEST)
        if arm=="B":
            original=(src/CS).read_text()
            candidate=change(original)
            (src/CS).write_text(candidate)
            (OUT/"binder.diff").write_text("".join(difflib.unified_diff(
                original.splitlines(True),candidate.splitlines(True),"stock/"+CS,"candidate/"+CS)))
        expected=initial|{TEST:sha(HERE/"controls.cs.txt"),CS:OLD if arm=="A" else NEW}
        assert sources(src)==expected
        path=WORK/("artifacts-"+arm)
        path.mkdir()
        (path/"tests").symlink_to(ROOT/"tests",target_is_directory=True)
        cmd=["dotnet","test",src/Path(TEST).parent/"RyuPy.Runtime.Tests.csproj","-c","Release","-m:1",
             "--artifacts-path",path,"-p:ExperimentalTextCoordinates=false",
             "--filter","FullyQualifiedName~BinderScratchTests|FullyQualifiedName~PyFunctionDefaultsTests",
             "--results-directory",OUT,"--logger",f"trx;LogFileName={arm}.trx"]
        subprocess.run(cmd,env=dict(os.environ,BIND_ORACLE=str(oracle),PYTHON=str(PY["312"])),check=True)
        tests=ET.parse(OUT/(arm+".trx")).findall(".//{*}UnitTestResult")
        assert tests and all(t.get("outcome")=="Passed" for t in tests)
        names=sorted(t.get("testName") for t in tests)
        assert sum("BinderScratchTests" in name for name in names)>=12
        test_names.append(names)
        dll=path/"bin/RyuPy.Runtime/release"/g.DLL
        assert sha(dll)==sha(path/"bin/RyuPy.Runtime.Tests/release"/g.DLL)
        assert sources(src)==expected
        rt[arm]=dll
    assert test_names[0]==test_names[1] and sha(rt["A"])!=sha(rt["B"])
    g.save(OUT/"identity.json",dict(base=PIN,trigger=os.environ["GITHUB_SHA"],cli=sha(g.CLI),
         runtime={a:sha(p) for a,p in rt.items()},oracle={a:sha(p) for a,p in PY.items()},
         binder=dict(A=OLD,B=NEW),optional=False,coordinates=False,tests=len(test_names[0]),timing=None))
    return rt


def repeated(text):
    # The third-party code is untouched. These are distinct additional applications, not original entry results.
    lines=text.splitlines()
    assert lines[1].startswith("from ") and lines[2]==""
    return lines[1]+'\ncount = int(input())\nfor iteration in range(count):\n'+''.join(
        ('    '+line if line else '')+'\n' for line in lines[3:])


def stage(workloads,rt):
    _,args=g.run.inputs(WORK)
    assert args[::2]==["-I"]*3
    roots={name:Path(p) for (name,_,_),p in zip(g.run.ARCHIVES,args[1::2],strict=True)}
    for name,(original,output) in ENTRIES.items():
        for repeated_case in (False,True):
            sample=ROOT/"tests/projects/entries"/(name+"_sample.py")
            assert sha(sample)==original
            tag=name+("-repeat" if repeated_case else "-original")
            dest=WORK/tag
            dest.mkdir()
            proof=OUT/tag
            proof.mkdir()
            src=dest/"source"
            folder=src/roots[name].name
            shutil.copytree(roots[name],folder)
            entry=src/(name+"_driver.py" if repeated_case else sample.name)
            if repeated_case:
                entry.write_text(repeated(sample.read_text()))
            else:
                shutil.copyfile(sample,entry)
            assert repeated_case or sha(entry)==original
            shutil.copyfile(entry,proof/entry.name)
            source_map={"__main__":sha(entry),**{k:v for k,v in INPUTS.items() if k.split('.')[0]==name}}
            snapshots=sources(src)
            expected={}
            for n in ((1,64,256) if repeated_case else (1,)):
                data=(str(n)+"\n").encode() if repeated_case else b""
                for key,p in PY.items():
                    data_out=run([p,"-BS",entry],dict(PATH="",PYTHONPATH=str(folder),LC_ALL="C.UTF-8",
                                 NO_COLOR="1",COLUMNS="80",PYTHONHASHSEED="0"),dest,data)
                    (proof/f"{key}-{n}.stdout").write_bytes(data_out)
                    if repeated_case:
                        assert data_out==(OUT/(name+"-original")/f"{key}-1.stdout").read_bytes()*n
                    else:
                        assert hashlib.sha256(data_out).hexdigest()==output
                    assert expected.setdefault(n,(data,data_out))==(data,data_out)
            # Compile one real CIL image and reuse its bytes across both JIT runtimes.
            jit=dest/"managed"
            b.md.build(entry,jit,rt["A"].parent,os.environ,dest,folder)
            original_files=g.freeze(jit)
            pe=jit/"internal"/(entry.stem+".dll")
            for suffix in ("module-environment.json",entry.stem+".source-plan.json"):
                shutil.copyfile(pe.parent/suffix,proof/suffix)
            records=g.read(pe.parent/(entry.stem+".source-plan.json"))['modules']
            emitted=g.read(pe.parent/"module-environment.json")['modules']
            assert len(emitted)==len(source_map) and {r["module"] for r in emitted}==set(source_map)
            assert all(r["compiled"] and r["execution"]=="LegacySingleton" for r in emitted)
            assert all(r["provider"] in (None,"user_source","csharp_runtime") for r in records.values())
            assert {k:sha(Path(v["source"])) for k,v in records.items() if v.get("provider")=="user_source"}==source_map
            for arm,dll in rt.items():
                frozen=g.exchange(jit,original_files,dll)
                for n,(data,want) in expected.items():
                    actual=run([jit/entry.stem],dict(CLEAN,DOTNET_ROOT=os.environ["DOTNET_ROOT"]),dest,data)
                    assert actual==want
                    (proof/f"jit-{arm}-{n}.stdout").write_bytes(actual)
                assert frozen==g.freeze(jit)
            assert snapshots==sources(src)
            g.save(proof/"jit.json",dict(pe=sha(pe),sources=source_map,original=not repeated_case))
            workloads[tag]=(entry,folder,source_map,dest,proof,expected,snapshots)
    shutil.rmtree(WORK/"app")


def deploy(tag, case, rt):
    entry,folder,smap,dest,proof,expected,snapshots=case
    refs=[]
    products={}
    for arm in "AB":
        moved=dest/("移 位 "+arm)
        where=proof/("standalone-"+arm)
        b.publish(entry,["-I",str(folder)],arm,"standalone",rt[arm],smap,moved,where)
        assert sources(entry.parent)==snapshots
        pe=where/(entry.stem+".dll")
        refs.append(pe.read_bytes())
        products[arm]=moved/entry.stem
        assert sha(rt[arm])==sha(where/g.DLL)
    g.save(proof/"pe.json",dict(equivalence=b.pe_timestamp_equivalence(*refs)))
    shutil.rmtree(entry.parent)
    shutil.rmtree(dest/"managed")
    assert not entry.parent.exists()
    frozen={arm:sources(p.parent) for arm,p in products.items()}
    g.save(proof/"products.json",frozen)
    for arm,p in products.items():
        assert sha(p)==g.read(proof/("standalone-"+arm)/"receipt.json")["exe"]
        for n,(data,want) in expected.items():
            with tempfile.TemporaryDirectory(dir=dest) as d:
                actual=run([p],CLEAN,d,data)
                assert actual==want and not list(Path(d).iterdir())
                (proof/f"aot-{arm}-{n}.stdout").write_bytes(actual)
        with tempfile.TemporaryDirectory(dir=dest) as d:
            prefix=proof/("loader-"+arm)
            env=dict(CLEAN,LD_DEBUG="libs,files",LD_DEBUG_OUTPUT=str(prefix))
            actual=run([p],env,d,expected[1][0])
            assert actual==expected[1][1] and not list(Path(d).iterdir())
            log,=proof.glob(prefix.name+".*")
            loader=log.read_bytes()
            assert b"transferring control:" in loader and os.fsencode(p) in loader
            assert not any(x in loader.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr"))
    return products,frozen


def observe(p,dest,data,want,stats):
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        root=Path(temp)
        target=root/("stats.json" if stats else "rss")
        if stats:
            got=run([p],dict(CLEAN,RYUPY_STATS=str(target)),root,data)
            row=cost.allocation_record(target)
        else:
            # External GNU time only as a low-footprint reaper. Never emit duration.
            got=run(["/usr/bin/time","-f","%M","-o",target,p],CLEAN,root,data)
            row=dict(peak_kib=int(target.read_text()))
            assert row["peak_kib"]>0
        assert got==want and list(root.iterdir())==[target]
        return row


def pair(tag, case, deployed):
    entry,folder,smap,dest,proof,expected,snapshots=case
    products,frozen=deployed
    rows={}
    for n,(data,want) in expected.items():
        raw=[]
        for kind in ("stats","hwm"):
            for order in ORDER:
                block={}
                for arm in order:
                    block[arm]=observe(products[arm],dest,data,want,kind=="stats")
                raw.append(dict(kind=kind,order=order,obs=block))
        assert frozen=={arm:sources(p.parent) for arm,p in products.items()}
        g.save(proof/f"pairs-{n}.json",raw)
        def values(kind,key,arm):
            return [v["obs"][arm][key] for v in raw if v["kind"]==kind]
        alloc={a:values("stats","alloc_bytes",a) for a in "AB"}
        peak={a:values("hwm","peak_kib",a) for a in "AB"}
        assert len(alloc["A"])==len(peak["B"])==8
        ratios=[y/x for x,y in zip(alloc["A"],alloc["B"])]
        rows[n]=dict(alloc=alloc,hwm=peak,paired=statistics.median(ratios),
            all_lower=max(alloc["B"])<min(alloc["A"]),
            peak_guard=statistics.median(peak["B"])<=statistics.median(peak["A"])*1.05+512
                       and max(peak["B"])<=max(peak["A"])*1.10+1024)
    result=dict(scope=tag,rows=rows,timing=None)
    if len(expected)>1:
        # Separate exposure diagnostic, not time or inferred CPU. Reject nonlinear evidence.
        slopes={a:[] for a in "AB"}
        for x,y in [(1,64),(64,256)]:
            for a in "AB":
                cost_x=statistics.median(rows[x]["alloc"][a])
                cost_y=statistics.median(rows[y]["alloc"][a])
                slopes[a].append((cost_y-cost_x)/(y-x))
        result["marginal"]=slopes
        result["material"]=all(min(s)>0 and max(s)<=min(s)*1.05 for s in slopes.values()) and all(
            rows[k]["all_lower"] and rows[k]["paired"]<=0.95 for k in (64,256))
    result["guards"]=all(r["peak_guard"] and r["paired"]<=1.01 for r in rows.values())
    g.save(proof/"summary.json",result)
    return result


def main():
    rt=build()
    workloads={}
    stage(workloads,rt)
    result={}
    for tag,case in workloads.items():
        print("standalone",tag,flush=True)
        result[tag]=pair(tag,case,deploy(tag,case,rt))
    ident=g.read(OUT/"identity.json")
    assert sha(g.CLI)==ident["cli"] and all(sha(p)==ident["runtime"][arm] for arm,p in rt.items())
    g.save(OUT/"allocation.json",dict(results=result,promotion=False,timing=None,cp_allocations=None,
           steady_cpu=None,guarded=all(v["guards"] for v in result.values()),
           both_material=all(result[k+"-repeat"]["material"] for k in ENTRIES)))
    assert all(v["guards"] for v in result.values()), "allocation/peak guard"


if __name__=="__main__":
    main()
