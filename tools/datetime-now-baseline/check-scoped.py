"""Scoped explicit native fixed-offset datetime.now; real clock brackets; local CP-only."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, time, datetime, zoneinfo, re,textwrap
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixtures=[P(__file__).with_name(n).read_text() for n in ("now-case.py","combine-case.py")]
cli=root/"target/release/ryupy"
pins={"39":("3.9.25","51c704994bcd47a76be9fe08c07d47ab59153749","51f363d8594ec08f5856294aa4b7e062dd0221a6"),
"312":("3.12.13","a33d2d724cb33d25ee591b7e39fb2129d3a4dd9a","eb144cfdecfd5be38f3a5049eb40f95f1f903cc9")}
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def run(label,args,cwd,extra=None,timeout=240):
    env=dict(os.environ,PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH",None);env.pop("PYTHONHOME",None)
    env["TZ"]="UTC"
    env.update(extra or {})
    before=time.time_ns()
    p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=timeout)
    after=time.time_ns()
    brackets[label]=(before,after)
    receipt=dict(label=label,TZ=env["TZ"],before_ns=before,after_ns=after)
    (proof/(label+".bracket.json")).write_text(json.dumps(receipt)+"\n")
    print("CLOCK_BRACKET",json.dumps(receipt),flush=True)
    for name,value in (("stdout",p.stdout),("stderr",p.stderr)):
        (proof/(label+"."+name+".raw")).write_bytes(value)
    print("RAW",label,p.returncode,repr(p.stdout),repr(p.stderr),hash_bytes(p.stdout),hash_bytes(p.stderr),flush=True)
    return p.returncode,p.stdout,p.stderr
brackets={}
oracles={}
actuals={}
cases={}
for fixture in fixtures:
    for name,body in re.findall(r'^(?:if|elif) CASE == "([^"]+)":\n(.*?)(?=^elif CASE|\Z)',fixture,re.M|re.S):
        cases[name]=textwrap.dedent(body)
selected={"fixed_clock","held_now","old_local_held","values","callbacks","old_guards"}
assert selected<=set(cases)
cases={k:v for k,v in cases.items() if k in selected}
zones=("UTC","America/New_York","Asia/Kathmandu")
for tz in zones:
    p=P("/usr/share/zoneinfo")/tz
    assert p.is_file()
    print("HOST_TZ_DATA",tz,hash_bytes(p.read_bytes()),flush=True)
for label in ("UTC","America/New_York","Asia/Kathmandu"):
    assert zoneinfo.ZoneInfo(label)
print("NATIVE_LOCAL_TIMEZONE_HELD ADR0167; no local now execution; CP-only child TZ unchanged",flush=True)
offsets={"utc":0,"named":20700000000,"positive-fraction":10807123456,"negative-fraction":-32405654321,"wide":72000000000}
epoch=datetime.datetime(1970,1,1)
def validate_now_row(label,row,expected):
    before,after=brackets[label]
    _,name,*tail=row
    y,mo,d,h,mi,s,us,fold=map(int,tail[:8])
    assert fold==0 and tail[8:10]==["True","True"] and int(tail[10])==expected[name] and tail[11]=="0",row
    diff=datetime.datetime(y,mo,d,h,mi,s,us)-epoch
    ns=((diff.days*86400+diff.seconds)*1000000+diff.microseconds-expected[name])*1000
    assert before-1000000 <= ns <= after+1000000,(label,row,before,after,ns)
def validate_fixed(label,v,cp):
    assert v[0]==0 and not v[2],v
    before,after=brackets[label]
    lines=v[1].decode().splitlines()
    clocks=[float(l.split()[1]) for l in lines if l.startswith("clock ")]
    assert len(clocks)==2 and all(before-1000000 <= x*1e9 <= after+1000000 for x in clocks),(label,clocks)
    actual=[l.split() for l in lines if l.startswith("now ")]
    missing=[l for l in lines if l.startswith("missing ")]
    assert len(actual)==5 and {r[1] for r in actual}==set(offsets) and not missing
    for row in actual:validate_now_row(label,row,offsets)
    print("FIXED_CLOCK_BRACKET_OK",label,"cp_actual" if cp else "native_actual","five labels",flush=True)
def validate_extra(label,v):
    assert v[0]==0 and not v[2],v
    lines=v[1].decode().splitlines()
    assert len(lines)==7
    assert lines[:5]==[name+" NotImplementedError datetime.now requires an explicit native fixed timezone" for name in ("omitted","none","none-keyword","fake","custom")]
    assert lines[5]=="events [] []"
    validate_now_row(label,lines[6].split(),{"utc-keyword":0})
    print("NOW_NATIVE_GUARD_KEYWORD_OK",label,flush=True)
def validate_held(v):
    assert v[0]==0 and not v[2],v
    lines=v[1].decode().splitlines()
    assert len(lines)==7
    assert lines[0]=="custom-error NotImplementedError datetime.now requires an explicit native fixed timezone []"
    assert lines[1]=="member True"
    assert lines[2]=="integer NotImplementedError datetime.now requires an explicit native fixed timezone"
    assert all(lines[i].startswith(name+" TypeError ") for i,name in ((3,"unknown"),(4,"duplicate"),(5,"too-many")))
    assert lines[6]=="metadata NotImplementedError function lexical qualname is not available",lines[6]
    print("NOW_HELD_METADATA_AND_CALLBACK_OK",flush=True)
def validate_local(label,v,tz):
    assert v[0]==0 and not v[2],v
    before,after=brackets[label]
    rows=[l.split() for l in v[1].decode().splitlines() if l.startswith("local ")]
    assert len(rows)==2
    for row in rows:
        _,name,*tail=row
        y,mo,d,h,mi,s,us,fold=map(int,tail[:8])
        assert tail[8:]==["True","True"]
        instant=datetime.datetime(y,mo,d,h,mi,s,us,tzinfo=zoneinfo.ZoneInfo(tz),fold=fold)
        ns=int(instant.timestamp()*1e9)
        assert before-1000000<=ns<=after+1000000,(label,row,ns)
    known=[l.split() for l in v[1].decode().splitlines() if l.startswith("known ")]
    assert len(known)==2
    for _,t,iso,fold in known:
        d=datetime.datetime.fromtimestamp(int(t),zoneinfo.ZoneInfo(tz))
        assert iso==d.replace(tzinfo=None).isoformat() and int(fold)==d.fold
    print("CP_LOCAL_ONLY_BRACKET_KNOWN_FOLD_OK",label,tz,flush=True)
probe="""import sys,datetime,_datetime,pathlib,hashlib,json
p=pathlib.Path(datetime.__file__);b=p.read_bytes()
print(json.dumps(dict(version=sys.version.split()[0],source=str(p),origin=datetime.__spec__.origin,blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest(),sha256=hashlib.sha256(b).hexdigest(),actual_c_builtin=datetime.datetime is _datetime.datetime and datetime.date is _datetime.date and datetime.time is _datetime.time,c_origin=_datetime.__spec__.origin)))
"""
for k,(ver,blob,c_blob) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and rec["blob"]==blob and rec["actual_c_builtin"] and rec["c_origin"] not in (None,"frozen"),rec
    print("CP_DATETIME_SOURCE_LOCK",k,blob,c_blob,flush=True)
    for tz in zones:
        label="cp"+k+"-local-"+tz.replace("/","-")
        path=P(__file__).with_name("local-cp-only.py")
        result=run(label,[py,"-IBS",path],work,{"TZ":tz})
        validate_local(label,result,tz)
        print("SKIP_NATIVE_LOCAL",label,flush=True)
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        label="cp"+k+"-"+name
        v=run(label,[py,"-IBS",script],folder)
        assert v[0]==0 and not v[2],v
        if name=="fixed_clock":validate_fixed(label,v,True)
        oracles[k,name]=v
        shutil.rmtree(folder)
def native(label,mode):
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_text(cases[mode])
    print("SOURCE", label,hash_bytes(script.read_bytes()),"no source override",flush=True)
    for pic in ("0","1"):
        # Separate cwd for fixtures written at runtime.
        cwd=work/(label+"-jit"+pic);cwd.mkdir()
        v=run(label+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
        actuals[mode,"jit"+pic]=v
        if mode=="fixed_clock":validate_fixed(label+"-jit"+pic,v,False)
        if mode=="native_extra":validate_extra(label+"-jit"+pic,v)
        if mode=="held_now":validate_held(v)
        print("JIT_EXACT",label,pic,{k:v==oracles[k,mode] for k in pins} if mode in selected else "native-only guard",flush=True)
    out=work/(label+"-build")
    cwd=work/(label+"-buildcwd");cwd.mkdir()
    a=run(label+"-build",[cli,"--native",script,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
    receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
    print("AOT_PHYSICAL",label,json.dumps(receipts),flush=True)
    dist=out/"entry.dist"
    if a[0]!=0:
        assert not (dist/"entry").exists()
        print("AOT_REJECTED",label,"NO_PE_ILC",not receipts["ilc"] and not receipts["pe"],flush=True);return
    exe=dist/"entry";assert exe.is_file() and exe.read_bytes()[:4]==bytes([127,69,76,70])
    assert receipts["ilc"] and receipts["pe"] and receipts["host"]
    rsp,=list(out.rglob("*.ilc.rsp"))
    text=rsp.read_text(encoding="utf-8-sig")
    assert "RyuPy.Runtime.dll" in text and "entry.dll" in text and "RyuPy.CPython.dll" not in text and "libpython" not in text.lower()
    pe=next(p for p in out.rglob("entry.dll") if p.parent.name.startswith("attempt-"))
    assert pe.read_bytes()[:2]==b"MZ"
    print("PE_ILC_HASH",label,hash_bytes(pe.read_bytes()),hash_bytes(rsp.read_bytes()),flush=True)
    assert not any(p.suffix in (".py",".pyc") or "libpython" in p.name.lower() or p.name=="cpython-provider.json" for p in dist.rglob("*"))
    moved=work/(label+" moved");shutil.move(dist,moved)
    # Remove original fixture and all build products before moving the executable.
    shutil.rmtree(folder);shutil.rmtree(out)
    assert not folder.exists() and not out.exists()
    cwd=work/(label+"-movedcwd");cwd.mkdir()
    loader=work/(label+"-loader")
    v=run(label+"-moved",[moved/"entry"],cwd,{"PATH":"","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(loader)})
    files=list(work.glob(loader.name+".*"));assert len(files)==1
    raw=b"".join(f.read_bytes() for f in files)
    assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    (proof/(label+"-loader.raw")).write_bytes(raw)
    actuals[mode,"moved"]=v
    if mode=="fixed_clock":validate_fixed(label+"-moved",v,False)
    if mode=="native_extra":validate_extra(label+"-moved",v)
    if mode=="held_now":validate_held(v)
    print("MOVED_EXACT",label,{k:v==oracles[k,mode] for k in pins} if mode in selected else "native-only guard","loader",hash_bytes(raw),flush=True)
cases["native_extra"]=P(__file__).with_name("native-extra.py").read_text()
for mode in cases:
    native("native-"+mode,mode)
assert all((mode,arm) in actuals for mode in set(cases) for arm in ("jit0","jit1","moved"))
assert all(actuals["old_local_held",arm][0]==0 and not actuals["old_local_held",arm][2] and hash_bytes(actuals["old_local_held",arm][1])=="a5182880556fd29fe0ef21022f3998ccc481e3b850e3d2297665a81c8ec1ff43" for arm in ("jit0","jit1","moved"))
for mode in ("values","callbacks","old_guards"):
    assert all(actuals[mode,arm]==oracles[k,mode] for arm in ("jit0","jit1","moved") for k in pins)
print("NOW_FIXED_SCOPED_COMPLETE_LOCAL_HELD",flush=True)
