import hashlib,json,os,pathlib,shutil,subprocess,sys
root,work,cli,audit,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
def run(args,cwd=None,env=None):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL_EXEC",str(args[0]),r.returncode,r.stdout,r.stderr,flush=True)
    return r.returncode,r.stdout,r.stderr
def succeed(args,cwd=None,env=None):
    status,out,err=run(args,cwd,env);assert status==0,(args,status,out,err);return out,err
def check_pe(path,label):
    pe=json.loads(subprocess.check_output(["dotnet",audit,path]))
    methods=pe["Methods"]
    variants=[m for m in methods if "$source_proof$" in m["Name"]]
    guards=[(m,j) for m in methods for j,i in enumerate(m["IL"]) if i["Op"]=="ldstr" and i["Arg"]=="@source-companion-guard"]
    generated=[(m["Name"],i["Arg"]) for m in methods for i in m["IL"] if i["Op"]=="ldstr" and isinstance(i["Arg"],str) and i["Arg"].startswith("@compile-generated-unit")]
    expected=0 if label=="limits" else 1
    direct=1 if label in ("billing","telemetry","limits") else 0
    assert len(variants)==len(guards)==expected and len(generated)==expected+direct,(label,variants,guards,generated)
    assert sum("m0_direct" in m for m,v in generated)==direct and all(v=="@compile-generated-unit" for m,v in generated)
    admission=[i["Arg"] for m in methods for i in m["IL"] if i["Op"]=="call" and "AdmitCompiledEvaluationSites" in str(i["Arg"])]
    assert len(admission)==(1 if label in ("explicit","eval_limits","telemetry") else 0),(label,admission)
    if expected:
        variant=variants[0];owner,index=guards[0];name=variant["Name"];il=owner["IL"]
        assert variant["Attributes"]&7==1 and sum(m==name for m,v in generated)==1 and "m0_issue" in owner["Name"]
        calls=[j for j,i in enumerate(il) if i["Op"]=="call" and i["Arg"]==name]
        assert len(calls)==1 and not any(i["Op"]=="ldftn" and i["Arg"]==name for m in methods for i in m["IL"])
        call=calls[0]
        branch=[j for j,i in enumerate(il) if index<j<call and i["Op"].startswith(("brtrue","brfalse"))]
        assert len(branch)==1,(label,il)
        j=branch[0];jump=il[j]["Arg"];offsets={i["Offset"]:n for n,i in enumerate(il)}
        def reachable(start):
            todo=[start];seen=set()
            while todo:
                k=todo.pop()
                if k in seen or not 0<=k<len(il):continue
                seen.add(k);i=il[k];op=i["Op"]
                if op in ("ret","throw","rethrow"):continue
                if op in ("br","br.s"):todo.append(offsets[i["Arg"]]);continue
                if op.startswith(("brtrue","brfalse")):todo.append(offsets[i["Arg"]])
                todo.append(k+1)
            return seen
        yes,no=(reachable(offsets[jump]),reachable(j+1)) if il[j]["Op"].startswith("brtrue") else (reachable(j+1),reachable(offsets[jump]))
        assert call in yes and call not in no,(label,call,yes,no)
        fallback=[k for k in no-yes if il[k]["Op"]=="call" and "PyPic::CallValue[" in str(il[k]["Arg"]) and il[k]["CallArgs"]==5]
        assert len(fallback)==1,(label,il)
        def loc(i):
            op=i["Op"]
            if op.startswith("ldloc.") and op[-1].isdigit():return int(op[-1])
            return i["Arg"] if op in ("ldloc","ldloc.s") else None
        guard_call=next(k for k,i in enumerate(il) if k>index and i["Op"]=="call" and "PyOps::CallBuiltin[" in str(i["Arg"]))
        guard_stores=[k for k in range(index,guard_call) if il[k]["Op"]=="stelem"]
        assert len(guard_stores)==6 and il[guard_stores[2]-1]["Op"]=="ldstr"
        wrapper,wrapper_origin,_,source,generator,generator_origin=[loc(il[k-1]) for k in guard_stores]
        assert None not in (wrapper,wrapper_origin,source,generator,generator_origin)
        count=il[call]["CallArgs"];assert count>=4
        private_args=[loc(i) for i in il[call-count:call]]
        assert None not in private_args and private_args[0]==source and private_args[-3:]==[generator,generator_origin,wrapper],(label,private_args,il)
        arr=[k for k in no-yes if k<fallback[0] and il[k]["Op"]=="newarr"]
        assert len(arr)==1 and loc(il[arr[0]-2])==wrapper
        fallback_stores=[k for k in sorted(no-yes) if arr[0]<k<fallback[0] and il[k]["Op"]=="stelem"]
        fallback_args=[loc(il[k-1]) for k in fallback_stores]
        assert fallback_args==private_args[:-3] and fallback_args[0]==source,(label,fallback_args,private_args,il)
        compile_index=next(k for k,i in enumerate(variant["IL"]) if i["Op"]=="ldstr" and i["Arg"]=="@compile-generated-unit")
        vc=next(k for k,i in enumerate(variant["IL"]) if k>compile_index and i["Op"]=="call" and "PyOps::CallBuiltin[" in str(i["Arg"]))
        vstores=[k for k in range(compile_index,vc) if variant["IL"][k]["Op"]=="stelem"];assert len(vstores)==8
        def arg(i):
            op=i["Op"]
            if op.startswith("ldarg.") and op[-1].isdigit():return int(op[-1])
            return i["Arg"] if op in ("ldarg","ldarg.s") else None
        assert variant["IL"][vstores[2]-1]["Arg"]==il[guard_stores[2]-1]["Arg"]
        assert [arg(variant["IL"][k-1]) for k in vstores[5:]]==[0,count-3,count-2],(label,variant["IL"])
        print("EXACT_PIC_FALLBACK_CAPTURE",label,wrapper,source,generator,generator_origin,private_args,fallback_args,il[fallback[0]]["Offset"],il[fallback[0]]["Arg"],flush=True)
        print("ACTUAL_PRIVATE_PE",label,name,variant["Signature"],variant["Attributes"],"guard",il[index]["Offset"],"branch",il[j]["Offset"],il[j]["Op"],jump,"call",il[call]["Offset"],"eval_admission",admission,flush=True)
    else:print("ACTUAL_PE_NO_INDIRECT_AUTHORITY",label,generated,flush=True)
    return hashlib.sha256(path.read_bytes()).hexdigest()
negative={
 "limits":b"direct compiled control 7 record.indirect.py\nuncertified runtime same bytes ['bridge']\nuncertified dynamic wrapper [('generator', 'record'), 'bridge']\nuncertified escaped public value ['bridge']\nuncertified dynamic alias [('generator', 'record'), 'bridge']\nactual wrapper replacement [('generator', 'record'), 'replacement wrapper']\nuncertified restored public alias [('generator', 'record'), 'bridge']\nactual compile replacement ['bridge', ('replacement compile', 'record.indirect.py', 'exec')]\n",
 "eval_limits":b"control 6\nrefused same source text\nrefused fake code\nrefused non dictionary\nrefused unproven Legacy caller\nrecovered 6 ['builder', 'bridge', 'builder']\n",
}
source=input_text=b"def record():\n    return value"
cases={"billing":root/"tests/validation/native_source_companion/billing.py","telemetry":root/"tests/validation/native_source_companion/telemetry.py","limits":root/"tests/validation/native_source_companion/limits.py","explicit":root/"tests/validation/native_source_companion_eval/explicit.py","eval_limits":root/"tests/validation/native_source_companion_eval/limits.py"}
# 先完成新正/负实物，其次保留原两业务与旧真实拒绝。
for label in ("explicit","eval_limits","billing","limits","telemetry"):
    src=cases[label];d=work/label;d.mkdir();entry=d/(label+".py");shutil.copyfile(src,entry)
    print("EXACT_SOURCE",label,hashlib.sha256(src.read_bytes()).hexdigest(),flush=True)
    if label in negative: expected=negative[label]
    else:
        expected,e=succeed([cp39,"-EBS",entry]);assert not e
        cp,e=succeed([cp312,"-EBS",entry]);assert cp==expected and not e
    def native(args,cwd=None,env=None):
        r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True,input=source if label=="limits" else None)
        print("ACTUAL_NATIVE",label,r.returncode,r.stdout,r.stderr,flush=True)
        if label=="telemetry":
            assert r.returncode==1 and expected.startswith(r.stdout) and len(r.stdout)<len(expected)
            assert r.stdout.endswith(b"execute bridge effect\n") and b"native eval cannot inherit unproven caller builtins" in r.stderr
        else:assert r.returncode==0 and r.stdout==expected and not r.stderr,(label,r.stdout,expected,r.stderr)
        return r.returncode,r.stdout,r.stderr
    jit=native([cli,"--native","run",entry],d)
    out=d/"out";succeed([cli,"--native","build",entry,"--onefile","-o",out],d)
    rsp=list((out/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
    refs=[x.strip().removeprefix("-r:").strip('"') for x in rsp[0].read_text().splitlines()]
    actual=[pathlib.Path(x) for x in refs if x.endswith("/"+label+".dll")]
    assert len(actual)==1 and actual[0].is_file()
    digest=check_pe(actual[0],label);print("ACTUAL_ILC_PE_HASH",label,digest,hashlib.sha256(rsp[0].read_bytes()).hexdigest(),flush=True)
    moved=work/("moved-"+label);moved.mkdir()
    exe=out/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
    app=moved/"app";shutil.copy2(exe,app);shutil.rmtree(d)
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    physical=native([app],moved/"empty",env);assert physical==jit
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_PHYSICAL_MOVED",label,hashlib.sha256(app.read_bytes()).hexdigest(),len(physical[1]),physical[0],flush=True)
print("COMPLETE_EXPLICIT_GENERATED_EVAL_WITH_LEGACY_BOUNDARY")
