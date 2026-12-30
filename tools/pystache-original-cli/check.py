"""Original released Pystache CLI, CP oracle and strict native first-wall diagnostics."""
import base64,csv,hashlib,io,json,os,pathlib,re,shutil,stat,subprocess as sp,sys,urllib.request,zipfile
P=pathlib.Path
ROOT=P.cwd().resolve();WORK=P(os.environ["WORKROOT"]).resolve();UP=P(os.environ["PYSTACHE_TAG"]).resolve()
PROOF=WORK/"receipts";PROOF.mkdir()
TAG="531a0ecea00a696423175ef46c319b29408dc3e2"
WHEEL="pystache-0.6.8-py3-none-any.whl"
HASH="7211e000974a6e06bce2d4d5cad8df03bcfffefd367209117376e4527a1c3cb8"
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):return H(p.read_bytes())
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+bytes([0])+b).hexdigest()
def dump(n,v):(PROOF/(n+".json")).write_text(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True))
def env(extra=None):
    e={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_","LD_","DYLD_","VIRTUAL_ENV","CONDA_PREFIX"))}
    e.update(PYTHONUTF8="1",PYTHONIOENCODING="utf-8",PYTHONHASHSEED="0",PYTHONDONTWRITEBYTECODE="1",TZ="UTC",LC_ALL="C.UTF-8")
    e.update(extra or {})
    return e
def raw(label,cmd,cwd,extra=None,timeout=240):
    p=sp.run(list(map(str,cmd)),cwd=cwd,env=env(extra),capture_output=True,timeout=timeout)
    for k,v in (("stdout",p.stdout),("stderr",p.stderr)):(PROOF/(label+"."+k+".raw")).write_bytes(v)
    print("RAW",label,p.returncode,repr(p.stdout),repr(p.stderr),H(p.stdout),H(p.stderr),flush=True)
    return p.returncode,p.stdout,p.stderr
def git(*args):return sp.check_output(["git","-C",str(UP),*args])
assert git("rev-parse","HEAD").decode().strip()==TAG
assert not git("status","--porcelain","--untracked-files=all")
meta=json.load(urllib.request.urlopen("https://pypi.org/pypi/pystache/0.6.8/json",timeout=30))
file,=[f for f in meta["urls"] if f["filename"]==WHEEL]
assert file["digests"]["sha256"]==HASH and file["url"].startswith("https://files.pythonhosted.org/")
with urllib.request.urlopen(file["url"],timeout=60) as r:
    data=r.read()
assert H(data)==HASH and len(data)==file["size"]
source=WORK/"official-wheel-source";source.mkdir()
with zipfile.ZipFile(io.BytesIO(data)) as z:
    infos=z.infolist();names=[q.filename for q in infos if not q.is_dir()]
    assert len(names)==len(set(names))
    for q in infos:
        n=pathlib.PurePosixPath(q.filename)
        assert not n.is_absolute() and ".." not in n.parts and "\\" not in q.filename and not stat.S_ISLNK(q.external_attr>>16)
    records=[n for n in names if n.endswith(".dist-info/RECORD")];assert len(records)==1
    record=records[0];rows=list(csv.reader(io.StringIO(z.read(record).decode("utf-8"))))
    assert all(len(r)==3 for r in rows) and len({r[0] for r in rows})==len(rows) and {r[0] for r in rows}==set(names)
    receipt={}
    for n,digest,size in rows:
        b=z.read(n)
        if n==record:assert digest==size==""
        else:
            assert digest=="sha256="+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode() and int(size)==len(b),(n,digest,size)
        receipt[n]={"sha256":H(b),"size":len(b)}
        dest=source/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
license_src=(UP/"LICENSE").read_bytes();assert blob(license_src)=="42be9d6460251a1161c5fea142e2d03be85fbf4c"
license_names=[n for n in names if n.endswith("/LICENSE")]
assert any((source/n).read_bytes()==license_src for n in license_names)
metadata=next(n for n in names if n.endswith(".dist-info/METADATA"))
requirements=[l for l in (source/metadata).read_text().splitlines() if l.startswith("Requires-Dist:")]
# Active CP3.12 runtime dependencies must be zero; extras and <3.10 condition are not active.
assert all("extra ==" in l or ("importlib-metadata" in l.lower() and "python_version <" in l and "3.10" in l) for l in requirements),requirements
runtime=[];tests=[];generated=[]
for n in names:
    if not n.startswith("pystache/") or not n.endswith(".py"):continue
    b=(source/n).read_bytes()
    if n=="pystache/_version.py":
        assert not (UP/n).exists();generated.append(n)
    else:
        assert (UP/n).is_file() and (UP/n).read_bytes()==b,("wheel/tag mismatch",n)
    (tests if n.startswith("pystache/tests/") else runtime).append(n)
assert generated==["pystache/_version.py"] and len(runtime)>=16
dump("source-inventory",{"tag":TAG,"wheel":WHEEL,"wheel_sha256":HASH,"records":receipt,"runtime_py":sorted(runtime),"test_py":sorted(tests),"generated":generated,"license_sha256":H(license_src),"metadata_requires_dist":requirements})
print("PYSTACHE_ORIGINAL_INVENTORY",len(names),len(runtime),len(tests),len(generated),H(license_src),flush=True)
def verify_source():
    assert all(sha(source/n)==r["sha256"] for n,r in receipt.items())
    assert not git("status","--porcelain","--untracked-files=all")
verify_source()
data_root=WORK/"external-invoice-data";data_root.mkdir()
(data_root/"invoice.mustache").write_text("<h1>{{invoice.id}} — {{invoice.customer}}</h1>\n{{#invoice.lines}}{{>line}}{{/invoice.lines}}{{^invoice.notes}}<p>No notes</p>{{/invoice.notes}}\nEscaped {{invoice.html}} Raw {{{invoice.html}}}\nMissing [{{invoice.unknown}}]\n",encoding="utf-8")
(data_root/"line.mustache").write_text("<p>{{name}} × {{qty}} = {{amount}}</p>\n",encoding="utf-8")
(data_root/"context.json").write_text(json.dumps({"invoice":{"id":"INV-07","customer":"李明 & Co","lines":[{"name":"仪器","qty":2,"amount":"20.00"},{"name":"Lens","qty":1,"amount":"5.50"}],"notes":[],"html":"<b>ok & ready</b>"}},ensure_ascii=False),encoding="utf-8")
(data_root/"bad.json").write_text('{"invoice":',encoding="utf-8")
inputs={p.name:sha(p) for p in data_root.iterdir()}
dump("input-hashes",inputs)
def input_check():assert {p.name:sha(p) for p in data_root.iterdir()}==inputs
cases={"invoice":["invoice.mustache","context.json"],"literal":["Hello {{name}}! {{#items}}[{{.}}]{{/items}} {{^none}}empty{{/none}}","{\"name\":\"世界 & Co\",\"items\":[1,2],\"none\":false}"],"bad_json":["invoice.mustache","bad.json"],"arity":["invoice.mustache"]}
py=WORK/"cp312/bin/python";entry=source/"pystache/commands/render.py";cli=ROOT/"target/release/ryupy"
assert raw("cp-provenance",[py,"-IBS","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],WORK)==(0,b"cpython 3.12.13\n",b"")
oracle={}
for n,args in cases.items():
    value=raw("cp-"+n,[py,"-BS",entry,*args],data_root,{"PYTHONPATH":str(source)})
    if n in ("invoice","literal"):
        assert value[0]==0 and not value[2] and value[1],(n,value)
        (PROOF/("cp-"+n+".html")).write_bytes(value[1])
    else:assert value[0]!=0 and value[2],(n,value)
    oracle[n]=value;input_check();verify_source()
# Original relevant upstream tests from the verified wheel, only if actually present.
test_names=["test_renderer","test_parser","test_context","test_loader","test_locator"]
available=[n for n in test_names if (source/"pystache/tests"/(n+".py")).is_file()]
if available:
    tr=raw("cp-original-tests",[py,"-BS","-m","unittest",*["pystache.tests."+n for n in available]],data_root,{"PYTHONPATH":str(source)},timeout=240)
    count=re.search(rb"Ran (\d+) tests? in ",tr[2]);dump("upstream-tests",{"modules":available,"exit":tr[0],"count":int(count.group(1)) if count else None,"stderr_sha256":H(tr[2])})
else:dump("upstream-tests",{"modules":[],"status":"not packaged"})
verify_source();input_check()
def plan(label,paths):
    assert paths,(label,"source-plan missing")
    for f in paths:
        rows=json.loads(f.read_text())["modules"]
        selected={n:v for n,v in rows.items() if n.startswith("pystache") and v.get("provider")=="user_source"}
        for n,v in selected.items():
            p=P(v["source"]);assert p.is_relative_to(source) and sha(p)==receipt[p.relative_to(source).as_posix()]["sha256"]
            assert v["status"]=="source_selected" and not v["provenance_authorized"] and v["catalog"] is None
        dump(label+"-source-plan",{"sha256":sha(f),"selected":selected})
        print("PYSTACHE_SOURCE_PLAN",label,len(selected),sha(f),flush=True)
# Run the exact original entry, no Python runtime path or shim.
jit_ok=True
for pic in ("0","1"):
    v=raw("native-jit"+pic+"-invoice",[cli,"--native","run",entry,"-I",source,"--",*cases["invoice"]],data_root,{"RYUPY_PIC":pic},timeout=360)
    print("JIT_EXACT",pic,v==oracle["invoice"],flush=True)
    jit_ok=jit_ok and v==oracle["invoice"]
    input_check()
    plan("jit"+pic,list(entry.parent.rglob("*.source-plan.json")))
if jit_ok:
    for n,args in cases.items():
        if n=="invoice":continue
        for pic in ("0","1"):
            v=raw("native-jit"+pic+"-"+n,[cli,"--native","run",entry,"-I",source,"--",*args],data_root,{"RYUPY_PIC":pic},timeout=360)
            print("JIT_EXACT",pic,n,v==oracle[n],flush=True);input_check()
# Independent real standalone.
out=WORK/"native-build"
build=raw("native-build",[cli,"--native",entry,"--mode","standalone","-I",source,"-o",out],data_root,timeout=1200)
plan("aot",list(out.rglob("*.source-plan.json")))
dist=out/"render.dist";pe=list(out.rglob("render.dll"));rsp=list(out.rglob("*.ilc.rsp"))
print("AOT_PHYSICAL",build[0],len(pe),len(rsp),flush=True)
if build[0]:
    assert not (dist/"render").exists()
    print("PYSTACHE_FIRST_WALL",build[0],"no executable",flush=True);sys.exit(0)
assert pe and len(rsp)==1 and (dist/"render").read_bytes()[:4]==bytes([127,69,76,70])
rsp_text=rsp[0].read_text(encoding="utf-8-sig")
assert "RyuPy.Runtime.dll" in rsp_text and "render.dll" in rsp_text and "RyuPy.CPython.dll" not in rsp_text and "libpython" not in rsp_text.lower()
entry_pe=next(x for x in pe if x.parent.name.startswith("attempt-"))
assert entry_pe.read_bytes()[:2]==b"MZ"
sys.path[:0]=[str(ROOT/"tests"),str(ROOT/"tests/aot")]
from application_layout import application_layout
lay=application_layout(dist,require_canonical=True);manifest=json.loads(lay.manifest.read_text())
assert lay.entry_kind=="native_aot" and lay.entry_name=="render"
names={m["name"] for m in manifest["modules"]}
assert {"pystache","pystache.renderer","pystache.parser","pystache.context","pystache.renderengine","pystache._version"}<=names
reader=WORK/"pe-reader";reader.mkdir()
for n in ("PeAudit.csproj","Program.cs"):shutil.copy2(ROOT/"tests/validation/foreach_pe_audit"/n,reader/n)
assert raw("pe-reader-build",["dotnet","build",reader/"PeAudit.csproj","-c","Release","-o",reader/"binout"],reader)[0]==0
r=sp.run(["dotnet",str(reader/"binout/PeAudit.dll"),str(entry_pe)],cwd=WORK,env=env(),capture_output=True,timeout=120)
assert r.returncode==0
pe_data=json.loads(r.stdout);assert pe_data["Sha256"].lower()==sha(entry_pe)
methods={m["Name"]:m for m in pe_data["Methods"]};regs={}
for m in methods.values():
    if "::__init_functions[" not in m["Name"]:continue
    il=m["IL"]
    for i,x in enumerate(il):
        if x["Op"]!="call":continue
        arg=str(x["Arg"]);assert not any(n in arg for n in ("RegisterStock","RegisterProvider","RyuPy.CPython")),arg
        kind=next((n for n in ("RegisterSourceLocated","RegisterRetryAwareSourceLocated","RegisterCallableRetrySourceLocated","RegisterInstanceSourceLocated") if arg.startswith("[RyuPy.Runtime]RyuPy.Runtime.PyModules::"+n+"[")),None)
        if not kind:continue
        t=il[i-(9 if kind=="RegisterInstanceSourceLocated" else 16):i]
        assert t[0]["Op"]=="ldstr"
        initializer=t[7 if kind=="RegisterInstanceSourceLocated" else 8]
        assert initializer["Op"]=="ldftn" and initializer["Arg"] in methods and methods[initializer["Arg"]]["IL"]
        name=t[0]["Arg"];assert name not in regs
        regs[name]={"registration":kind,"initializer":initializer["Arg"]}
assert {"pystache","pystache.renderer","pystache.parser","pystache.context","pystache.renderengine","pystache._version"}<=set(regs)
dump("physical-aot",{"pe_sha256":sha(entry_pe),"ilc_sha256":sha(rsp[0]),"registrations":regs})
assert not any(x.suffix in (".py",".pyc",".dll") or "libpython" in x.name.lower() or x.name=="cpython-provider.json" for x in dist.rglob("*"))
moved=WORK/"moved Pystache";shutil.move(dist,moved)
input_check();verify_source();shutil.rmtree(source);shutil.rmtree(UP);shutil.rmtree(out)
assert not source.exists() and not UP.exists() and not out.exists()
for n,args in cases.items():
    loader=WORK/("loader-"+n)
    v=raw("native-moved-"+n,[moved/"render",*args],data_root,{"PATH":"","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(loader)},timeout=120)
    traces=list(WORK.glob(loader.name+".*"));assert traces
    audit=b"".join(t.read_bytes() for t in traces)
    assert b"transferring control" in audit and not re.search(rb"libpython|RyuPy[.]CPython|libcoreclr|libhostfxr",audit,re.I)
    print("MOVED_EXACT",n,v==oracle[n],"loader",H(audit),flush=True)
    input_check()
    if n=="invoice" and v!=oracle[n]:break
print("PYSTACHE_DIAGNOSTIC_COMPLETE_NOT_COMPATIBILITY",flush=True)
