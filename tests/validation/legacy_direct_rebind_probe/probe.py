import hashlib,json,pathlib,shutil,subprocess,sys
root,work,cli,audit,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
fixtures=root/"tests/validation/legacy_direct_rebind_probe"
def run(args,cwd=None,env=None):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL",args[0],r.returncode,r.stdout,r.stderr,flush=True)
    return r.returncode,r.stdout,r.stderr
def ok(args,cwd=None,env=None):
    c,o,e=run(args,cwd,env);assert c==0,(args,c,o,e)
    return o,e
def pe_check(path,label):
    d=json.loads(subprocess.check_output(["dotnet",audit,path]))
    methods=d["Methods"]
    names=("typed_call","dynamic_call") if label=="baseline" else ("direct","direct_typed","frozen_call","failed_call")
    for name in names:
        method=[m for m in methods if "::m" in m["Name"] and ("_"+name+"[") in m["Name"]]
        if not method and name in ("frozen_call","failed_call") and label=="cross":continue
        assert len(method)==1,(name,[m["Name"] for m in method])
        m=method[0]
        print("ACTUAL_METHOD",label,name,m["Signature"],[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"] if i["Op"] in ("call","callvirt","ldsfld","brtrue","brfalse","brtrue.s","brfalse.s","bne.un","bne.un.s")],flush=True)
    # 普通初始hot链真实CIL：这里仅观察，不以签名文字定义语义。
    if label=="baseline":
        for source,target in (("typed_call","scalar"),("dynamic_call","dynamic")):
            method=next(m for m in methods if "::m" in m["Name"] and ("_"+source+"[") in m["Name"])
            calls=[i["Arg"] for i in method["IL"] if i["Op"]=="call" and "::m" in str(i["Arg"]) and ("_"+target+"[") in str(i["Arg"])]
            print("ACTUAL_ORDINARY_DIRECT_CALL",source,target,calls,flush=True)
def audit_public_arm(methods,label,source,target):
    method=next(m for m in methods if "::m" in m["Name"] and ("_"+source+"[") in m["Name"])
    il=method["IL"]
    def calls(pattern):
        return [i for i in il if i["Op"]=="call" and pattern in str(i["Arg"])]
    identity=calls("PyOps::Is[");assert len(identity)==1,(label,source,identity)
    direct=[i for i in calls("::m") if ("_"+target+"[") in str(i["Arg"])]
    slow=calls("PyPic::CallValue");assert len(direct)==len(slow)==1,(label,source,direct,slow)
    # 实际getter/setter的精确字段，不从函数名/前缀推测字段身份。
    setters=[m for m in methods if "::__mod_set_" in m["Name"]]
    public=[]
    for setter in setters:
        items=setter["IL"]
        for ix,n in enumerate(items):
            if n["Op"]!="ldstr" or n["Arg"]!=target:continue
            branch=next(i for i in items[ix+1:] if i["Op"].startswith("brfalse"))
            stores=[i["Arg"] for i in items[ix+1:] if i["Offset"]<branch["Arg"] and i["Op"]=="stsfld"]
            public.extend(stores)
    assert len(set(public))==1,(label,target,public)
    field=public[0]
    loads=[i for i in il if i["Op"]=="ldsfld" and i["Arg"]==field]
    assert len(loads)==1 and loads[0]["Offset"]<identity[0]["Offset"],(label,source,field,loads)
    private=[i["Arg"] for i in il if i["Op"]=="ldsfld" and loads[0]["Offset"]<i["Offset"]<identity[0]["Offset"] and i["Arg"]!=field]
    assert len(private)==1,(label,source,private)
    assert not any(i["Op"]=="stsfld" and i["Arg"]==private[0] for m in setters for i in m["IL"])
    branch=[i for i in il if i["Op"].startswith(("brfalse","brtrue")) and identity[0]["Offset"]<i["Offset"]<min(direct[0]["Offset"],slow[0]["Offset"])]
    assert len(branch)==1,(label,source,branch)
    # 两个真实分支在汇合前分别遇到直接/动态调用；不依赖发射布局方向。
    offsets={i["Offset"]:n for n,i in enumerate(il)}
    def first_call(start):
        stack=[start];seen=set();found=set()
        while stack:
            off=stack.pop()
            if off in seen:continue
            seen.add(off);n=offsets[off];i=il[n]
            if off==direct[0]["Offset"]:found.add("direct");continue
            if off==slow[0]["Offset"]:found.add("slow");continue
            if i["Op"] in ("ret","throw","rethrow"):continue
            if i["Op"] in ("br","br.s","leave","leave.s"):stack.append(i["Arg"]);continue
            if i["Op"].startswith(("brtrue","brfalse","beq","bne","bge","ble","bgt","blt")):stack.append(i["Arg"])
            if n+1<len(il):stack.append(il[n+1]["Offset"])
        return found
    first=branch[0];index=offsets[first["Offset"]]
    arms=[first_call(first["Arg"]),first_call(il[index+1]["Offset"])]
    assert {"direct"} in arms and {"slow"} in arms,(label,source,arms)
    if label=="baseline":
        assert not any(i["Op"] in ("newarr","newobj","box") for i in il)
    print("ACTUAL_PUBLIC_FAST_SLOW",label,source,field,private[0],"identity",identity[0]["Offset"],"branch",branch[0],"direct",direct[0],"slow",slow[0],flush=True)

for label in ("baseline","entry","cross","rebind","crosscase"):
    d=work/label;d.mkdir();f=d/(label+".py")
    if label in ("rebind","crosscase"):
        case=root/"tests/cases/function_definition"/("public_dynamic_rebind" if label=="rebind" else "public_dynamic_cross")
        shutil.copyfile(case/"entry.py",f)
        if label=="crosscase":shutil.copyfile(case/"subject.py",d/"subject.py")
    else:
        shutil.copyfile(fixtures/(label+".py"),f)
        if label=="cross":shutil.copyfile(fixtures/"subject.py",d/"subject.py")
    print("EXACT_SOURCE",label,hashlib.sha256(f.read_bytes()).hexdigest(),flush=True)
    a,e=ok([cp39,"-EBS",f],d);assert not e
    b,e=ok([cp312,"-EBS",f],d);assert not e and a==b
    c,jit,err=run([cli,"--native","run",f],d)
    print("DIFFERENTIAL_JIT",label,"MATCH" if (c,jit,err)==(0,a,b"") else "DIFF",flush=True)
    expected=a
    if label=="entry":
        old=b"direct after actual deletion raised NameError name 'target' is not defined []"
        new=b"legacy exported deletion refused NotImplementedError"
        assert expected.count(old)==1;expected=expected.replace(old,new)
    if label=="cross":
        old=b"subject internal direct typed returned 105 [('subject typed replacement', 5)]"
        new=b"subject internal direct typed returned 6 []"
        assert expected.count(old)==1;expected=expected.replace(old,new)
    assert (c,jit,err)==(0,expected,b""),(label,c,jit,err,expected)
    target=d/"out";ok([cli,"--native","build",f,"--onefile","-o",target],d)
    rsp=list((target/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
    refs=[x.strip().removeprefix("-r:").strip('"') for x in rsp[0].read_text().splitlines()]
    actual=[pathlib.Path(x) for x in refs if x.endswith("/"+label+".dll")];assert len(actual)==1 and actual[0].is_file()
    print("ACTUAL_PE_HASH",label,hashlib.sha256(actual[0].read_bytes()).hexdigest(),flush=True)
    methods=json.loads(subprocess.check_output(["dotnet",audit,actual[0]]))["Methods"]
    if label in ("baseline","entry","cross"):pe_check(actual[0],label)
    if label=="baseline":audit_public_arm(methods,label,"dynamic_call","dynamic")
    elif label in ("entry","cross"):audit_public_arm(methods,label,"direct","target")
    elif label=="crosscase":audit_public_arm(methods,label,"inside","calculate")
    moved=work/("moved-"+label);moved.mkdir();app=moved/"app";exe=target/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
    shutil.copy2(exe,app);shutil.rmtree(d)
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    physical=run([app],moved/"empty",env);assert physical==(c,jit,err)
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_MOVED",label,hashlib.sha256(app.read_bytes()).hexdigest(),physical[0],"CP_MATCH",physical==(0,a,b""),flush=True)
print("COMPLETE_ACTUAL_LEGACY_PUBLIC_DYNAMIC_CORRECTION")
