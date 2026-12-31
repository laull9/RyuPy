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
def native(stem, source):
    out=work/(stem+"-jit")
    run(stem+"-jit-build",[cli,"--native","build",source,"-o",out])
    dll=out/"internal"/(stem+".dll")
    assert dll.read_bytes()[:2]==b"MZ"
    print("PE",stem,sha(dll),flush=True)
    a=run(stem+"-pic0",[out/stem],dict(env,RYUPY_PIC="0"))
    b=run(stem+"-pic1",[out/stem],dict(env,RYUPY_PIC="1"))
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
    p=run(stem+"-moved-source-deleted",[moved/stem],{"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8","TZ":"UTC","PYTHONHASHSEED":"0"})
    assert p.stdout==a.stdout and p.stderr==b"" and not source.exists() and sha(moved/stem)==old
    return p
f=work/"probe.py";shutil.copyfile(suite/"probe.py",f)
print("SOURCE",sha(f),flush=True)
def parse(p):
    assert p.stderr==b""
    rows=p.stdout.decode().splitlines()
    r=[l.split("|") for l in rows if l.startswith("R|")]
    b=[l.split("|") for l in rows if l.startswith("B|")]
    c=[l for l in rows if l.startswith("C|")]
    assert len(r)==45 and len(b)==3 and len(c)==1 and len(rows)==49
    return r,b,c
cp=[]
cp_raw=[]
for interpreter in (cp39,cp312):
    p=run("CP-"+interpreter.parent.parent.name,[interpreter,"-B",f])
    r,b,c=parse(p);cp.append((r,b,c));cp_raw.append(p.stdout)
    assert hashlib.sha256(p.stdout).hexdigest()=="48889e9f430ca899aa4aff9e620e29bb5583b66e686f9046c5c6cff013f457a2"
    for row in r[:33]:
        label=row[1]
        if " square " in label:
            root,d=map(int,label.split(" square ")); n=root*root+d
        else:
            n={"False":0,"True":1}.get(label)
            if n is None: n=int(label)
        z=int(row[3])
        assert row[2]=="OK" and row[4:]==["int","[]"] and z*z<=n<(z+1)*(z+1),row
    assert all(row[2:4]==["ERR","ValueError"] and row[4]=="isqrt() argument must be nonnegative" for row in r[33:35])
    assert all(row[2:4]==["ERR","TypeError"] for row in r[35:39])
    assert r[39][2:]==["OK","9","int","['class slot']"]
    assert r[40][2:]==["ERR","ValueError","isqrt() argument must be nonnegative","False","['negative']"]
    assert r[41][2:]==["OK",str(2**64),"int","['wide']"]
    assert r[42][2:]==["ERR","ValueError","index failure","True","['failure']"]
    assert r[43][2:4]==["ERR","TypeError"] and r[43][-1]=="[]"
    assert r[44][2:4]==["ERR","TypeError"] and r[44][-1]=="['invalid']"
    assert all(row[2:4]==["ERR","TypeError"] and row[-1]=="[]" for row in b)
assert cp[0]==cp[1] and cp_raw[0]==cp_raw[1]
p=native("probe",f);r,b,c=parse(p)
assert c==cp[0][2]
assert p.stdout==cp_raw[0], "strict CP raw mismatch"
print("STRICT 45 isqrt values/errors/callbacks +3 binder +sqrt control raw exact dual CP",flush=True)
for stem in ("m3_5_math_exact_values","m3_5_math_exact_callbacks"):
    source=work/(stem+".py")
    original=pathlib.Path.cwd()/"tests/e2e/phase3"/source.name
    shutil.copyfile(original,source)
    print("FROZEN_CONTROL",stem,sha(source),flush=True)
    a=run(stem+"-CP39",[cp39,"-B",source])
    b=run(stem+"-CP312",[cp312,"-B",source])
    p=native(stem,source)
    expected={"m3_5_math_exact_values":"6ae2f31bd4ca515d7c544a9f476d4a97659e56fcd64c7e14f3794003a83f5be5","m3_5_math_exact_callbacks":"873113d60923c8c6b6486a2b5416f6af6b97cbf29d45ca4f9ca1150eb2fabff4"}[stem]
    assert hashlib.sha256(a.stdout).hexdigest()==expected
    assert a.stdout==b.stdout==p.stdout and a.stderr==b.stderr==p.stderr==b""
print("STRICT original gcd/lcm values and callbacks exact dual CP/PIC0/PIC1/moved OneFile",flush=True)
