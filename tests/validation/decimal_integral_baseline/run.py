"""Strict finite integral product gate; genuine dual CP and exact native streams."""
import hashlib, os, pathlib, shutil, subprocess, sys, collections
P = pathlib.Path
product, fixture_origin, bound_origin, work, cli, cp39, cp312 = map(P, sys.argv[1:])
work.mkdir()
fixture = work/"fixture.py"
shutil.copyfile(fixture_origin, fixture)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
source_sha = sha(fixture)
assert source_sha=="f6d5f4ea35a21d382f4933de36afe868cad8dc05d8b3b4885ad1ffc48314df5c"
print("SOURCE", source_sha, "bound", sha(bound_origin), flush=True)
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
cp_raws=[]
for cp,version in ((cp39,"3.9.25"),(cp312,"3.12.13")):
    p=observe("CP-version-"+version,[cp,"-V"])
    assert p.returncode==0 and p.stdout.decode().strip()=="Python "+version
    p=observe("CP-"+version,[cp,"-B",fixture])
    result=parse(p)
    expected(result[0]); cp_results.append(result); cp_raws.append(p.stdout)
print("RESOURCE_HELD: no CP positive bound fixture execution, no astronomical conversion or MemoryError claim",flush=True)
cp_a,cp_b=cp_results
assert cp_raws[0]==cp_raws[1] and cp_a==cp_b
assert hashlib.sha256(cp_raws[0]).hexdigest()=="ec5a370db5549bdb7409144ff6736dd64704b7da55deb4689e538ff0539642e8"
expected_native=cp_raws[0]
held_messages={"held.format":"decimal finite-value scope does not support nonempty format specifications",
               "held.add":"decimal finite-value scope does not support __add__"}
for op,message in held_messages.items():
    key=("hold",op)
    original=("|".join(("R",*key,*cp_a[0][key]))+"\n").encode()
    replacement=("|".join(("R",*key,"ERR","NotImplementedError",message))+"\n").encode()
    assert expected_native.count(original)==1
    expected_native=expected_native.replace(original,replacement,1)
print("STRICT_EXPECTED_NATIVE_SHA",hashlib.sha256(expected_native).hexdigest(),flush=True)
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
    assert p.stdout==expected_native, "native output differs from dual CP except the exact two existing holds"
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
moved=work/"relocated"
shutil.move(one,moved)
before=sha(moved/"fixture")
assert [x.name for x in moved.iterdir()]==["fixture"] and not fixture.exists()
p=observe("OneFile-moved-no-source",[moved/"fixture"],cwd=work,clean=True)
rows,controls=parse(p)
assert controls==cp_a[1] and p.stdout==results[0][0]==expected_native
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
# Independent native-only result-expansion controls. No CP execution of these.
bound=work/"bounds.py"
shutil.copyfile(bound_origin,bound)
bound_sha=sha(bound)
bound_ops=("int","math.trunc","math.floor","math.ceil","__int__","__trunc__","__floor__","__ceil__")
bound_values=("1E+1000000","-11E+999999","0E+1000000000","-0E+1000000000")
bound_lines=[]
for v in bound_values:
    for op in bound_ops:
        if v.startswith(("0E","-0E")):
            bound_lines.append("|".join(("B",v,op,"OK","int","0")))
        else:
            bound_lines.append("|".join(("B",v,op,"ERR","NotImplementedError",
                "decimal finite-value scope does not support integral result exceeds native decimal expansion limit")))
bound_expected=("\n".join(bound_lines)+"\n").encode()
bout=work/"bound-jit"
p=observe("bound-native-only-JIT-build",[cli,"--native","build",bound,"-o",bout])
assert p.returncode==0
bapp=bout/"bounds"; bdll=bout/"internal"/"bounds.dll"
assert bapp.is_file() and bdll.read_bytes()[:2]==b"MZ"
print("BOUND_PE",sha(bdll),flush=True)
for pic in ("0","1"):
    p=observe("bound-native-only-JIT-PIC"+pic,[bapp],extra={"RYUPY_PIC":pic})
    assert p.returncode==0 and p.stderr==b"" and p.stdout==bound_expected
bnative=work/"bound-native"
p=observe("bound-native-only-OneFile-build",[cli,"--native","build",bound,"--onefile","-o",bnative])
assert p.returncode==0
bone=bnative/"bounds.onefile"; binner=bnative/"bounds.dist"/"bounds"
assert [x.name for x in bone.iterdir()]==["bounds"]
assert (bone/"bounds").read_bytes()[:4]==b"\x7fELF" and binner.read_bytes()[:4]==b"\x7fELF"
print("BOUND_ONEFILE",sha(bone/"bounds"),"innerELF",sha(binner),flush=True)
assert sha(bound)==bound_sha
bound.unlink()
bmoved=work/"bound-moved"
shutil.move(bone,bmoved)
before=sha(bmoved/"bounds")
assert not bound.exists() and [x.name for x in bmoved.iterdir()]==["bounds"]
p=observe("bound-native-only-OneFile-moved",[bmoved/"bounds"],clean=True)
assert p.returncode==0 and p.stderr==b"" and p.stdout==bound_expected
assert sha(bmoved/"bounds")==before and [x.name for x in bmoved.iterdir()]==["bounds"]
print("STRICT_ACCEPTED: exact dualCP 208 projections/8 binding/6 old finite controls, exact two prior NI controls; "
      "PIC0/PIC1/moved OneFile; separate native-only 16 expansion holds/16 zero projections, same execution axes.",flush=True)
