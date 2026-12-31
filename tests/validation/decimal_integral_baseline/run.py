"""Independent original-510b observation; expected NI is not a product pass."""
import hashlib, os, pathlib, shutil, subprocess, sys, collections
P = pathlib.Path
product, fixture_origin, work, cli, cp39, cp312 = map(P, sys.argv[1:])
work.mkdir()
fixture = work/"fixture.py"
shutil.copyfile(fixture_origin, fixture)
held = work/"cp_held_resource.py"
held.write_text("from decimal import Decimal\nprint(repr(Decimal('1E+1000000000')))\n", encoding="utf8")
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
source_sha = sha(fixture)
print("SOURCE", source_sha, "held", sha(held), flush=True)
env = {k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","RYUPY_RUNTIME_DIR")}
env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0")
labels=set()
def observe(label, argv, timeout=900, extra=None, cwd=work, clean=False):
    assert label not in labels, label
    labels.add(label)
    use_env = {"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8","TZ":"UTC","PYTHONHASHSEED":"0"} if clean else dict(env)
    if extra: use_env.update(extra)
    p = subprocess.run([str(a) for a in argv], cwd=cwd, env=use_env, capture_output=True, timeout=timeout)
    print("OBS",label,"exit",p.returncode,"stdout",len(p.stdout),"stderr",len(p.stderr),
          "SHA",hashlib.sha256(p.stdout).hexdigest(),hashlib.sha256(p.stderr).hexdigest(),flush=True)
    print("RAW_STDOUT",label,repr(p.stdout.decode("utf8", errors="replace")),flush=True)
    print("RAW_STDERR",label,repr(p.stderr.decode("utf8", errors="replace")),flush=True)
    return p
def parse(p):
    assert p.returncode==0 and p.stderr==b"", (p.returncode,p.stderr)
    rows={}; controls=[]
    for line in p.stdout.decode("utf8").splitlines():
        if line.startswith("C|"):
            controls.append(line); continue
        fields=line.split("|",5)
        assert len(fields)==6 and fields[0]=="R", line
        key=(fields[1], fields[2])
        assert key not in rows and fields[3] in ("OK","ERR"), line
        rows[key]=tuple(fields[3:])
    assert len(rows)==218 and len(controls)==6,(len(rows),len(controls))
    return rows,controls
def expected(rows):
    # No astronomical positive conversion: all nonzero positive exponents are bounded.
    # Reference identities ensure the normal public operation and direct special slots agree.
    for (value,op), result in rows.items():
        if value in ("arity","hold"): continue
        if op.startswith("__") and result[:2]==("ERR","AttributeError"):
            print("CP_VERSION_DIRECT_SLOT_ABSENT",value,op,result,flush=True); continue
        assert result[:2]==("OK","int"), (value,op,result)
        paired={"__int__":"int","__trunc__":"math.trunc","__floor__":"math.floor","__ceil__":"math.ceil"}.get(op)
        if paired: assert result==rows[(value,paired)]
    for key,v in {"0":("0","0","0"),"-0.00":("0","0","0"),
                  "0.0001":("0","0","1"),"-0.0001":("0","-1","0"),
                  "1E-1000000000":("0","0","1"),"-1E-1000000000":("0","-1","0"),
                  "9007199254740993.999":("9007199254740993","9007199254740993","9007199254740994"),
                  "-9007199254740993.0001":("-9007199254740993","-9007199254740994","-9007199254740993")}.items():
        assert tuple(rows[(key,op)][2] for op in ("int","math.floor","math.ceil"))==v,(key,v)
    for (value,op),result in rows.items():
        if value=="arity": assert result[:2] in (("ERR","TypeError"),("ERR","AttributeError")),(op,result)
        if value=="hold": assert result[0]=="OK",(op,result)

cp_results=[]
for cp,version in ((cp39,"3.9.25"),(cp312,"3.12.13")):
    p=observe("CP-version-"+version,[cp,"-V"])
    assert p.returncode==0 and p.stdout.decode().strip()=="Python "+version
    result=parse(observe("CP-"+version,[cp,"-B",fixture]))
    expected(result[0]); cp_results.append(result)
    p=observe("CP-only-resource-held-"+version,[cp,"-B",held])
    assert p.returncode==0 and p.stderr==b"" and p.stdout==b"Decimal('1E+1000000000')\n"
print("RESOURCE_HELD: no conversion executed for nonzero astronomical positive exponent; no MemoryError claim",flush=True)
cp_a,cp_b=cp_results
assert cp_a[1]==cp_b[1]
for key,row in cp_a[0].items():
    if key[0] not in ("arity","hold") and row[:2]==("OK","int") and cp_b[0][key][:2]==("OK","int"):
        assert row==cp_b[0][key],(key,row,cp_b[0][key])
for key,row in cp_a[0].items():
    if row != cp_b[0][key]: print("CP_VERSION_DELTA",key,row,cp_b[0][key],flush=True)
jit=work/"jit"
p=observe("JIT-build",[cli,"--native","build",fixture,"-o",jit])
assert p.returncode==0
app=jit/"fixture"
dll=jit/"internal"/"fixture.dll"
assert app.is_file() and dll.is_file() and dll.read_bytes()[:2]==b"MZ"
print("JIT_PE",sha(dll),sha(app),flush=True)
assert sha(fixture)==source_sha
results=[]
for pic in ("0","1"):
    p=observe("JIT-PIC"+pic,[app],extra={"RYUPY_PIC":pic})
    rows,controls=parse(p)
    assert controls==cp_a[1],("old finite controls",controls,cp_a[1])
    assert rows.keys()==cp_a[0].keys()
    results.append((p.stdout,rows))
assert results[0]==results[1]
native_root=work/"native-build"
p=observe("OneFile-build",[cli,"--native","build",fixture,"--onefile","-o",native_root])
assert p.returncode==0
one=native_root/"fixture.onefile"
inner=native_root/"fixture.dist"/"fixture"
assert [x.name for x in one.iterdir()]==["fixture"] and (one/"fixture").is_file()
assert (one/"fixture").read_bytes()[:4]==b"\x7fELF" and inner.read_bytes()[:4]==b"\x7fELF"
print("ONEFILE",sha(one/"fixture"),"innerELF",sha(inner),flush=True)
assert sha(fixture)==source_sha
fixture.unlink()
held.unlink()
moved=work/"relocated"
shutil.move(one,moved)
before=sha(moved/"fixture")
assert [x.name for x in moved.iterdir()]==["fixture"] and not fixture.exists()
p=observe("OneFile-moved-no-source",[moved/"fixture"],cwd=work,clean=True)
rows,controls=parse(p)
assert controls==cp_a[1] and p.stdout==results[0][0]
assert sha(moved/"fixture")==before and [x.name for x in moved.iterdir()]==["fixture"]
for op in sorted({op for (value,op) in rows if value not in ("arity","hold")}):
    statuses=collections.Counter()
    for key,value in rows.items():
        if key[0] in ("arity","hold") or key[1]!=op: continue
        if value==cp_a[0][key] and value==cp_b[0][key]: statuses["exact_both"]+=1
        elif value[:2]==("ERR","NotImplementedError"): statuses["explicit_NI"]+=1
        else: statuses["other_difference"]+=1
    print("CLASSIFY",op,dict(statuses),flush=True)
for key,value in rows.items():
    if key[0] in ("arity","hold"):
        print("BOUNDARY",key,"CP39",cp_a[0][key],"CP312",cp_b[0][key],"native",value,flush=True)
print("BASELINE_OBSERVED: 26 x 8 projections, 8 direct arity/keyword and 2 prior held controls, 6 finite controls;"
      " dual CP plus PIC0/PIC1 and moved OneFile. Not a compatibility pass for NI.",flush=True)
