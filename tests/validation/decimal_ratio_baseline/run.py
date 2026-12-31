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
def parse(p):
    assert p.stderr==b""
    rows=[l for l in p.stdout.decode().splitlines() if l.startswith("R|")]
    controls=[l for l in p.stdout.decode().splitlines() if l.startswith("C|")]
    assert len(rows)==22 and len(controls)==6
    return rows,controls
f=work/"ratio.py";shutil.copyfile(suite/"ratio.py",f)
print("SOURCE",sha(f),flush=True)
cp=[]
for interpreter in (cp39,cp312):
    p=run("CP-"+interpreter.parent.parent.name,[interpreter,"-B",f])
    rows,controls=parse(p);cp.append(p.stdout)
    for l in rows[:20]:
        assert "|ratio|OK|tuple|" in l and l.endswith("|int|int|True|1"),l
    assert rows[0].split("|")[5]=="(0, 1)" and rows[1].split("|")[5]=="(0, 1)"
    assert rows[4].split("|")[5]=="(6, 5)" and rows[6].split("|")[5]=="(1, 8)"
    assert all("|ERR|TypeError|" in l for l in rows[20:])
assert cp[0]==cp[1] and hashlib.sha256(cp[0]).hexdigest()=="069af78aa0ce2fda79e7ecf10d4233102351ab9be4b5983527dafb93e2b66bc9"
cp_controls=controls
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
p=native("ratio",f);rows,controls=parse(p);assert controls==cp_controls
assert p.stdout==cp[0], "strict CP raw mismatch"
print("STRICT 20 ratios +2 binder +6 old controls exact dual CP",flush=True)
b=work/"bounds.py";shutil.copyfile(suite/"bounds.py",b)
p=native("bounds",b)
expected=("B|1E+1000000|ERR|NotImplementedError|decimal finite-value scope does not support ratio numerator exceeds native decimal expansion limit\n"
          "B|-1E-1000000|ERR|NotImplementedError|decimal finite-value scope does not support ratio denominator expansion exceeds native decimal expansion limit\n"
          "B|0E+1000000000|OK|(0, 1)\n"
          "B|-0E-1000000000|OK|(0, 1)\n").encode()
assert p.stdout==expected
print("STRICT_BOUND_NATIVE_ONLY exact two bounded NI and two zero ratios, no CP astronomical conversion",flush=True)
