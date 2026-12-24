import hashlib,json,pathlib,shutil,subprocess,sys
root,work,cli,audit,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
fixtures=root/"tests/validation/legacy_typed_rebind_probe"
def run(args,cwd=None,env=None):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL",args[0],r.returncode,r.stdout,r.stderr,flush=True)
    return r.returncode,r.stdout,r.stderr
def ok(args,cwd=None,env=None):
    c,o,e=run(args,cwd,env);assert c==0,(args,c,o,e)
    return o,e
def pe_check(path,label):
    d=json.loads(subprocess.check_output(["dotnet",audit,path]))
    names=("direct_zero",) if label=="zero" else ("direct","direct_untouched")
    for name in names:
        methods=[m for m in d["Methods"] if "::m" in m["Name"] and ("_"+name+"[") in m["Name"]]
        assert len(methods)==1,(label,name,methods)
        m=methods[0]
        print("ACTUAL_TYPED_CIL",label,name,m["Signature"],[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"] if i["Op"] in ("call","callvirt","ldsfld","brtrue","brfalse")],flush=True)
for label in ("cross","zero","alias"):
    d=work/label;d.mkdir();f=d/(label+".py");shutil.copyfile(fixtures/(label+".py"),f)
    if label!="zero":shutil.copyfile(fixtures/"subject.py",d/"subject.py")
    print("EXACT_SOURCE",label,hashlib.sha256(f.read_bytes()).hexdigest(),flush=True)
    a,e=ok([cp39,"-EBS",f],d);assert not e
    b,e=ok([cp312,"-EBS",f],d);assert not e and a==b
    c,jit,err=run([cli,"--native","run",f],d)
    print("DIFFERENTIAL_JIT",label,"MATCH" if (c,jit,err)==(0,a,b"") else "DIFF",flush=True)
    if label!="alias":assert c==0 and not err
    target=d/"out";build=run([cli,"--native","build",f,"--onefile","-o",target],d)
    if label=="alias" and build[0]!=0:
        print("ACTUAL_ALIAS_PRECONDITION_REFUSED",build,flush=True);assert not (target/(label+".onefile")/label).is_file();continue
    assert build[0]==0,(label,build)
    rsp=list((target/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
    refs=[x.strip().removeprefix("-r:").strip('"') for x in rsp[0].read_text().splitlines()]
    actual=[pathlib.Path(x) for x in refs if x.endswith("/"+label+".dll")];assert len(actual)==1 and actual[0].is_file()
    print("ACTUAL_PE_HASH",label,hashlib.sha256(actual[0].read_bytes()).hexdigest(),flush=True);pe_check(actual[0],label)
    moved=work/("moved-"+label);moved.mkdir();app=moved/"app";exe=target/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
    shutil.copy2(exe,app);shutil.rmtree(d)
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    physical=run([app],moved/"empty",env)
    if c==0:assert physical==(c,jit,err)
    else:assert label=="alias" and physical[0]==c and physical[1]==jit
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_MOVED",label,hashlib.sha256(app.read_bytes()).hexdigest(),physical[0],"CP_MATCH",physical==(0,a,b""),flush=True)
print("COMPLETE_ACTUAL_TYPED_REBIND_BASELINE_DIAGNOSIS")
