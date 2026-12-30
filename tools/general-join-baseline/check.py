"""Exact-product general join baseline: original source, raw outcomes, and managed PE/ILC/moved receipts.
Diagnostic observations only; no timing or RSS."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
# Actual immutable baseline receipts: official 52712632179 jobs 163138392144/705/818.
frozen={
  "cp39-strings": [
    0,
    13,
    0,
    "e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-strings": [
    0,
    13,
    0,
    "e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-strings-pic0": [
    0,
    13,
    0,
    "e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-strings-pic1": [
    0,
    13,
    0,
    "e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-strings": [
    0,
    13,
    0,
    "e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-records": [
    0,
    176,
    0,
    "60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-records": [
    0,
    176,
    0,
    "60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-records-pic0": [
    0,
    176,
    0,
    "60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-records-pic1": [
    0,
    176,
    0,
    "60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-records": [
    0,
    176,
    0,
    "60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-str_concat": [
    0,
    19,
    0,
    "5743a9d17fb4110810d58f64fbb202c2309f12db38602947b1dfae9c54dc7f22",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-str_concat": [
    0,
    19,
    0,
    "5743a9d17fb4110810d58f64fbb202c2309f12db38602947b1dfae9c54dc7f22",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-str_concat-pic0": [
    0,
    19,
    0,
    "5743a9d17fb4110810d58f64fbb202c2309f12db38602947b1dfae9c54dc7f22",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-str_concat-pic1": [
    0,
    19,
    0,
    "5743a9d17fb4110810d58f64fbb202c2309f12db38602947b1dfae9c54dc7f22",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-str_concat": [
    0,
    19,
    0,
    "5743a9d17fb4110810d58f64fbb202c2309f12db38602947b1dfae9c54dc7f22",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-str_subclass": [
    0,
    223,
    0,
    "47a9b894ace1fad5b36de2286c7937034654a6b0263d897d0bb7ec9c1b5bd3d1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-str_subclass": [
    0,
    223,
    0,
    "47a9b894ace1fad5b36de2286c7937034654a6b0263d897d0bb7ec9c1b5bd3d1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-str_subclass-pic0": [
    0,
    223,
    0,
    "47a9b894ace1fad5b36de2286c7937034654a6b0263d897d0bb7ec9c1b5bd3d1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-str_subclass-pic1": [
    0,
    223,
    0,
    "47a9b894ace1fad5b36de2286c7937034654a6b0263d897d0bb7ec9c1b5bd3d1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-str_subclass": [
    0,
    223,
    0,
    "47a9b894ace1fad5b36de2286c7937034654a6b0263d897d0bb7ec9c1b5bd3d1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-list_subclass": [
    0,
    84,
    0,
    "1af98c19cf9d4b937a5488bd9a5023dfd0eff57d89f01fb6d7ed420f17905f7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-list_subclass": [
    0,
    84,
    0,
    "1af98c19cf9d4b937a5488bd9a5023dfd0eff57d89f01fb6d7ed420f17905f7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-list_subclass-pic0": [
    1,
    0,
    140,
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "8a54af7bb29d819a554480ec9f43077d03b93c44003d65f3cc60bb7c9810de06"
  ],
  "jit-list_subclass-pic1": [
    1,
    0,
    140,
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "8a54af7bb29d819a554480ec9f43077d03b93c44003d65f3cc60bb7c9810de06"
  ],
  "moved-list_subclass": [
    1,
    0,
    140,
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "8a54af7bb29d819a554480ec9f43077d03b93c44003d65f3cc60bb7c9810de06"
  ],
  "cp39-iter_order": [
    0,
    260,
    0,
    "0f8f44802c09cac7eee85c2424e3a72d1c30dd20f857255d160b6d54f3a0ff7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-iter_order": [
    0,
    260,
    0,
    "0f8f44802c09cac7eee85c2424e3a72d1c30dd20f857255d160b6d54f3a0ff7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-iter_order-pic0": [
    0,
    260,
    0,
    "0f8f44802c09cac7eee85c2424e3a72d1c30dd20f857255d160b6d54f3a0ff7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-iter_order-pic1": [
    0,
    260,
    0,
    "0f8f44802c09cac7eee85c2424e3a72d1c30dd20f857255d160b6d54f3a0ff7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-iter_order": [
    0,
    260,
    0,
    "0f8f44802c09cac7eee85c2424e3a72d1c30dd20f857255d160b6d54f3a0ff7c",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-raw_identity": [
    0,
    247,
    0,
    "940bf542de1d4d34e21b79ff40a7b3b87f951721cb1059e8682bc5c6a1eae9f1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-raw_identity": [
    0,
    247,
    0,
    "940bf542de1d4d34e21b79ff40a7b3b87f951721cb1059e8682bc5c6a1eae9f1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-raw_identity-pic0": [
    0,
    247,
    0,
    "940bf542de1d4d34e21b79ff40a7b3b87f951721cb1059e8682bc5c6a1eae9f1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-raw_identity-pic1": [
    0,
    247,
    0,
    "940bf542de1d4d34e21b79ff40a7b3b87f951721cb1059e8682bc5c6a1eae9f1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-raw_identity": [
    0,
    247,
    0,
    "940bf542de1d4d34e21b79ff40a7b3b87f951721cb1059e8682bc5c6a1eae9f1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-unicode": [
    0,
    514,
    0,
    "60255127de1e73fd31a004f53e7a0f3180c3bbca23add5ffd81b91c3d16850df",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-unicode": [
    0,
    514,
    0,
    "60255127de1e73fd31a004f53e7a0f3180c3bbca23add5ffd81b91c3d16850df",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-unicode-pic0": [
    0,
    514,
    0,
    "60255127de1e73fd31a004f53e7a0f3180c3bbca23add5ffd81b91c3d16850df",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-unicode-pic1": [
    0,
    514,
    0,
    "60255127de1e73fd31a004f53e7a0f3180c3bbca23add5ffd81b91c3d16850df",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-unicode": [
    0,
    514,
    0,
    "60255127de1e73fd31a004f53e7a0f3180c3bbca23add5ffd81b91c3d16850df",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-errors": [
    0,
    372,
    0,
    "58c2d0756d23edf8fdff4c1e0dfa3409a478f3c011a03889443c5d3f51895274",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-errors": [
    0,
    372,
    0,
    "58c2d0756d23edf8fdff4c1e0dfa3409a478f3c011a03889443c5d3f51895274",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-errors-pic0": [
    0,
    372,
    0,
    "58c2d0756d23edf8fdff4c1e0dfa3409a478f3c011a03889443c5d3f51895274",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-errors-pic1": [
    0,
    372,
    0,
    "58c2d0756d23edf8fdff4c1e0dfa3409a478f3c011a03889443c5d3f51895274",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-errors": [
    0,
    372,
    0,
    "58c2d0756d23edf8fdff4c1e0dfa3409a478f3c011a03889443c5d3f51895274",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ]
}
frozen_source={
  "strings": "6eb4ae05081bef0506ade9ffe79751598013998f0744bbe16a60d39d6a057c01",
  "records": "4827c7745ff004a2d21d55c44db13a792d6ecfb986857acf4efc2873ae2b75bd",
  "str_concat": "ad546d6de99c094c37bb0c25fc89098aa1e27c52cc43e0b5b5f4d9d194a4a0f0",
  "str_subclass": "ae951ba64bbc0e70c82796b3374e9f02e1afcef035e6aed2cc24dd329666ca28",
  "list_subclass": "291e540c36ca03f1eec588c2a37a6be1aa494bad401d491efbfc81d9597778e8",
  "iter_order": "cf887352cb20d97972391d764d4ee4737a073a20b8d94cec53376b9208b489d4",
  "raw_identity": "78076040cd8f8eca2b0ab2ccf338a988c46973c919dc9daca68ef836526fe385",
  "unicode": "ea9c2d5f27a227f900022a89cf111e77067901f3965f6b067505d3078fd4162d",
  "errors": "3d768cb1247fbcd28187ecb874e4b00f6f44110f317e44bc326e1a9a305e1e9b"
}
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
cp={"39":str(Path(CP39).resolve()),"312":str(Path(CP312).resolve())}


def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("RAW",label,p.returncode,p.stdout,p.stderr[:18000],
          "stdout_B",len(p.stdout),"stderr_B",len(p.stderr),
          "stdout_sha256",hashlib.sha256(p.stdout).hexdigest(),
          "stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    if label.startswith(("cp39-","cp312-","jit-","moved-")):
        actual=[p.returncode,len(p.stdout),len(p.stderr),hashlib.sha256(p.stdout).hexdigest(),hashlib.sha256(p.stderr).hexdigest()]
        assert actual==frozen[label],(label,actual,frozen[label])
        print("UNCHANGED_ORIGINAL_RAW",label,flush=True)
    return p

def triple(p):return p.returncode,p.stdout,p.stderr
def semantic(p):return p.returncode,p.stdout,p.stderr if p.returncode==0 else p.stderr.splitlines()[-1:]

def metadata(pe):
    reader=ROOT/"tests/validation/source_provenance/ci/pe_metadata.py"
    assert digest(reader)=="a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    saved=sys.argv[:];sys.argv=[str(reader),str(pe)]
    try:
        with redirect_stdout(io.StringIO()):return runpy.run_path(str(reader))
    finally:sys.argv=saved

def runtime_abi(pe,label):
    m=metadata(pe);tables,string,sig=m["tables"],m["string"],m["signature"]
    actual={}
    for i,row in enumerate(tables[2]):
        owner=(string(row[2]),string(row[1]))
        if owner not in (("RyuPy.Runtime","PyOps"),("RyuPy.Runtime","PyUnicodePoints")):continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            name=string(method[3])
            if (owner[1],name) not in (("PyOps","JoinText"),("PyUnicodePoints","Join")):continue
            assert method[2]&0x10 and method[0] and name not in actual
            actual[name]=sig(method[4])
    assert actual=={"JoinText":"00021c0e1c","Join":"00020e0e1d0e"},actual
    print("ACTUAL_RUNTIME_JOIN_METHODDEFS",label,digest(pe),actual,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];sites=[]
    for m in d["methods"]:
        instructions=(m.get("body") or {}).get("instructions",[])
        join_names=[i["offset"] for i in instructions if i.get("string")=="join"]
        routes=[]
        for i in instructions:
            t=i.get("target",{}); n=t.get("name",""); owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if owner.startswith("RyuPy.Runtime.") and (
                    n.startswith(("Call","Prepare","GetAttr","Invoke")) or n=="BindArgs"):
                routes.append([i["offset"],t])
        if join_names and routes:sites.append(dict(method=m["method"]["name"],join_literals=join_names,routes=routes))
    assert regs and sites,(label,regs,sites)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,sites=sites),indent=2))
    print("ACTUAL_ENTRY_PE",label,digest(pe),"registered",regs,"join_literal_methods",
          [(s["method"],s["join_literals"],len(s["routes"])) for s in sites],flush=True)
    # This is actual metadata and IL on the staged PE, not a dynamic invocation counter.

provenance.__globals__["verify_register"]=native_register
provenance.__globals__["verify_runtime_abi"]=runtime_abi

def original_source(case):
    if "path" not in case:return case["source"].encode()
    p=ROOT/case["path"]
    blob=subprocess.check_output(["git","hash-object",p],cwd=ROOT,text=True).strip()
    assert blob==case["blob"],(p,blob)
    source=p.read_bytes()
    if "sha256" in case:assert hashlib.sha256(source).hexdigest()==case["sha256"]
    return source

def one(label,case):
    source=original_source(case)
    with tempfile.TemporaryDirectory(prefix="join-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert entry.read_bytes()==source and digest(entry)==frozen_source[label]
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        assert all(p.returncode==0 for p in refs.values()),("CP input did not complete",label)
        print("CP_VERSION_EQUAL",label,triple(refs["39"])==triple(refs["312"]),flush=True)
        jits=[raw("jit-"+label+"-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=300)) for pic in ("0","1")]
        print("JIT_EXACT",label,[[triple(p)==triple(refs[t]) for t in cp] for p in jits],flush=True)
        assert semantic(jits[0])==semantic(jits[1]),("PIC state changed observable result",label)
        build=raw("build-"+label,run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
        assert entry.read_bytes()==source and original_source(case)==source
        if build.returncode:
            artifacts=list(dest.rglob("entry.dll"))+list(dest.rglob("*.ilc.rsp"))+list(dest.rglob("entry.onefile/entry"))
            first=re.search(rb"\[E\d+\] Error: [^\n]+",build.stderr)
            print("STATIC_FAILURE_STAGE",label,build.returncode,first.group(0) if first else None,[str(x) for x in artifacts],flush=True)
            raise AssertionError(("every original case built and moved; new static or build failure",label,artifacts))
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        proof=provenance(dest,dist/"entry",RUNTIME_SHA,label,None)
        assert list(bundle.iterdir())==[bundle/"entry"]
        proof.update(payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_ILC_ONEFILE",label,json.dumps(proof,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src);assert not src.exists() and list(moved.iterdir())==[binary]
        assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
        scratch=work/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=raw("moved-"+label,run([binary],ambient,clean,timeout=300))
        audit(binary,work,ambient,clean,lambda p:semantic(p)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        result={"cp39":triple(native)==triple(refs["39"]),"cp312":triple(native)==triple(refs["312"]),
                "jit_exact":[triple(native)==triple(p) for p in jits],"jit_semantic":[semantic(native)==semantic(p) for p in jits]}
        print("NATIVE_MOVED_DIFF",label,result,flush=True)
        assert all(result["jit_semantic"]),("physical result differs from actual JIT",label,result)
        if case["group"]=="workloads":
            assert result["cp39"] and result["cp312"] and all(result["jit_exact"]),("original workload differs",label,result)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("JOIN_BASELINE_DIAGNOSTIC_COMPLETE_NOT_TIMING_OR_RSS",GROUP,flush=True)
