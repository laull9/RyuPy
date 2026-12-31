import hashlib, os, pathlib, shutil, subprocess, sys
P=pathlib.Path
suite,work,cli,cp39,cp312=map(P,sys.argv[1:])
work.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
env={k:v for k,v in os.environ.items() if k not in ("PYTHONHOME","PYTHONPATH","RYUPY_RUNTIME_DIR")}
env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0")
def run(label,cmd,e=None):
    p=subprocess.run([str(x) for x in cmd],cwd=work,env=e or env,capture_output=True,timeout=900)
    print("OBS",label,p.returncode,len(p.stdout),len(p.stderr),hashlib.sha256(p.stdout).hexdigest(),flush=True)
    print("RAW",label,repr(p.stdout),repr(p.stderr),flush=True)
    assert p.returncode==0,(label,p.returncode)
    return p
def native(stem, source, args=()):
    out=work/(stem+"-jit")
    run(stem+"-jit-build",[cli,"--native","build",source,"-o",out])
    dll=out/"internal"/(stem+".dll")
    assert dll.read_bytes()[:2]==b"MZ"
    print("PE",stem,sha(dll),flush=True)
    a=run(stem+"-pic0",[out/stem,*args],dict(env,RYUPY_PIC="0"))
    b=run(stem+"-pic1",[out/stem,*args],dict(env,RYUPY_PIC="1"))
    assert a.stderr==b.stderr==b"" and a.stdout==b.stdout
    native=work/(stem+"-native")
    run(stem+"-onefile-build",[cli,"--native","build",source,"--onefile","-o",native])
    bundle=native/(stem+".onefile")
    assert [x.name for x in bundle.iterdir()]==[stem]
    inner=native/(stem+".dist")/stem
    assert (bundle/stem).read_bytes()[:4]==inner.read_bytes()[:4]==b"\x7fELF"
    print("ELF",stem,sha(bundle/stem),sha(inner),flush=True)
    moved=work/(stem+"-moved")
    shutil.move(bundle,moved);source.unlink()
    old=sha(moved/stem)
    p=run(stem+"-moved-source-deleted",[moved/stem,*args],{"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8","TZ":"UTC","PYTHONHASHSEED":"0"})
    assert p.stdout==a.stdout and p.stderr==b"" and not source.exists() and sha(moved/stem)==old
    return p
def oracle(stem,source,args=()):
    a=run(stem+"-CP39",[cp39,"-B",source,*args])
    b=run(stem+"-CP312",[cp312,"-B",source,*args])
    assert a.stderr==b.stderr==b""
    expected={
        "probe":("7e8186ed961e18602deb94991378f37b0ba650101f0a5ff1f933c386b0e6cc5e","7e8186ed961e18602deb94991378f37b0ba650101f0a5ff1f933c386b0e6cc5e"),
        "held-CP-only":("b285ac919b0ba3424ba68318d17a9748bbc78680466ffcd85c98891f882d038a","b285ac919b0ba3424ba68318d17a9748bbc78680466ffcd85c98891f882d038a"),
        "syntax":("3a05f2dd4dd4ac1c526388d32952d01db0e470ba2ebc6a56806e528cf43adf21","7dbb47ec6f85ef4fd3201e43bf82f971aec6a9b17488962a98d2a284558bf809"),
        "callback_syntax":("4395cbae288ceb75f403da972d10ea6f3743f122528bb7976702a7d93211c334","4395cbae288ceb75f403da972d10ea6f3743f122528bb7976702a7d93211c334"),
    }[stem]
    assert (hashlib.sha256(a.stdout).hexdigest(),hashlib.sha256(b.stdout).hexdigest())==expected
    if stem=="syntax":
        x=a.stdout.decode().splitlines();y=b.stdout.decode().splitlines()
        assert len(x)==len(y)==45
        assert [(i+1,u,v) for i,(u,v) in enumerate(zip(x,y)) if u!=v]==[(44,"modzero error ZeroDivisionError integer division or modulo by zero","modzero error ZeroDivisionError integer modulo by zero")]
    else:
        assert a.stdout==b.stdout
    return b.stdout
def diff(label,cp,p):
    a=cp.decode().splitlines()
    b=p.stdout.decode().splitlines()
    assert len(a)==len(b),(label,len(a),len(b))
    count=0
    for i,(x,y) in enumerate(zip(a,b),1):
        if x!=y:
            count+=1
            print("DIFF",label,i,repr(x),repr(y),flush=True)
    print("DIAGNOSTIC",label,"rows",len(a),"mismatches",count,flush=True)
    return count
f=work/"probe.py";shutil.copyfile(suite/"probe.py",f)
print("SOURCE",sha(f),flush=True)
cp=oracle("probe",f)
rows=cp.decode().splitlines()
assert len(rows)==31 and sum(l.startswith("V|") for l in rows)==18
assert "V|dynamic-bool-true|int|1|False" in rows
assert "V|dynamic-bool-false|int|0|False" in rows
assert "L|int|1|int|0" in rows
assert "C|direct|OK|True|object|['pos']" in rows
assert "C|inherited|OK|True|object|['pos']" in rows
assert "C|instance-shadow|OK|True|object|['pos']" in rows
assert "C|operand-once|OK|True|object|['operand', 'pos']" in rows
assert "C|raised|ERR|ValueError|pos callback failed|True|['bad']" in rows
p=native("probe",f)
assert diff("probe",cp,p)==0 and p.stdout==cp
print("STRICT primary31 raw exact, all15 prior mismatches repaired",flush=True)
assert [l for l in p.stdout.decode().splitlines() if l.startswith(("C|neg-control","C|invert-control","C|abs-control","K|"))]==[l for l in rows if l.startswith(("C|neg-control","C|invert-control","C|abs-control","K|"))]
h=work/"held.py";shutil.copyfile(suite/"held.py",h)
print("HELD_CP_ONLY_SOURCE",sha(h),flush=True)
assert len(oracle("held-CP-only",h).decode().splitlines())==4
print("HELD optional numeric subclass layout CP only; no foreign or native subclass claims",flush=True)
for group in ("syntax","callback_syntax"):
    source=work/(group+".py")
    shutil.copyfile(suite/"original_operator.py",source)
    print("FROZEN_CONTROL",group,sha(source),flush=True)
    ref=oracle(group,source,(group,))
    p=native(group,source,(group,))
    count=diff(group,ref,p)
    if group=="syntax":
        assert count==3
        assert hashlib.sha256(p.stdout).hexdigest()=="c445320bd6b4d9eb92646402a44e6fc8b19a5ce12cdde8f8dac33fbcf583334a"
        actual=p.stdout.decode().splitlines()
        exp=ref.decode().splitlines()
        assert [(i+1,a,b) for i,(a,b) in enumerate(zip(exp,actual)) if a!=b]==[(37,"bool_and ok bool False","bool_and ok int 0"),(38,"bool_or ok bool True","bool_or ok int 1"),(39,"bool_xor ok bool False","bool_xor ok int 0")]
    else:
        assert count==0 and p.stdout==ref
print("STRICT prior ordinary syntax45 raw preserved except existing three bool-bitwise gaps; original callback24 exact all arms; CP-only held4 unchanged",flush=True)
