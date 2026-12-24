import hashlib,json,pathlib,shutil,subprocess,sys
root,work,cli,audit,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
base=root/"tests/validation/native_source_generator"
known=b"def invoice(units):\n    total = base\n    total += units * 2\n    total += units * 3\n    total += units * 5\n    return total"
def run(args,cwd=None,env=None,input=None):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,input=input,capture_output=True)
    print("ACTUAL",args[0],r.returncode,r.stdout,r.stderr,flush=True);return r.returncode,r.stdout,r.stderr
def ok(args,cwd=None,env=None,input=None):
    c,o,e=run(args,cwd,env,input);assert c==0,(args,c,o,e);return o,e
for label in ("billing","telemetry","cross_module","unproven_equal","rebound_entry"):
    d=work/label;d.mkdir();f=d/(label+".py");shutil.copyfile(base/(label+".py"),f)
    if label=="cross_module":shutil.copyfile(base/"foreign_builder.py",d/"foreign_builder.py")
    print("EXACT_ORIGINAL",label,hashlib.sha256(f.read_bytes()).hexdigest(),flush=True)
    positive=label in ("billing","telemetry")
    if positive:
        a,e=ok([cp39,"-EBS",f],d);assert not e
        b,e=ok([cp312,"-EBS",f],d);assert a==b and not e
    def native(args,cwd,env=None):
        out,e=ok(args,cwd,env,known if label=="unproven_equal" else None);assert not e
        if positive:assert out==a
        elif label=="cross_module":assert out==b"cross module refused ['project']\ncross module replacement foreign.generated.py exec ['project', 'project']\n"
        elif label=="unproven_equal":
            assert out==b"same runtime text refused ['untrusted']\nreplacement preserved ['untrusted', 'untrusted', ('replacement', 'invoice.generated.py', 'exec')]\npublic dictionary equal text refused\n"
        else:assert out.count(b"dynamic builder refused")==3 and out.count(b"actual replacements")==3
        return out
    jit=native([cli,"--native","run",f],d)
    target=d/"out";ok([cli,"--native","build",f,"--onefile","-o",target],d)
    rsp=list((target/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
    refs=[x.strip().removeprefix("-r:").strip('"') for x in rsp[0].read_text().splitlines()]
    actual=[pathlib.Path(x) for x in refs if x.endswith("/"+label+".dll")];assert len(actual)==1 and actual[0].is_file()
    pe=json.loads(subprocess.check_output(["dotnet",audit,actual[0]]))
    sites=[m["Name"] for m in pe["Methods"] for i in m["IL"] if i["Op"]=="ldstr" and isinstance(i["Arg"],str) and i["Arg"].startswith("@compile-generated-unit")]
    assert bool(sites)==positive,(label,sites)
    print("ACTUAL_ORIGINAL_GENERATED_PE",label,sites,hashlib.sha256(actual[0].read_bytes()).hexdigest(),flush=True)
    moved=work/("moved-"+label);moved.mkdir();app=moved/"app"
    exe=target/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
    shutil.copy2(exe,app);shutil.rmtree(d)
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    assert native([app],moved/"empty",env)==jit
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_ORIGINAL_MOVED",label,hashlib.sha256(app.read_bytes()).hexdigest(),len(jit),flush=True)
print("ALL_ORIGINAL_REAL_GENERATOR_GATES_COMPLETE")
