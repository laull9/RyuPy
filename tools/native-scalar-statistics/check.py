"""Exact opt-in integer layout consumer of unmodified CPython statistics.py.

The two CPython installations are independent oracles and source snapshots.
The business fixture is always compiled/executed by the native RyuPy CLI.
Unsupported source diagnostics are preserved, not treated as compatibility.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT=Path.cwd()
H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT=sys.argv[1:]
CLI=str(Path(CLI).resolve())
OUT=Path(OUT);OUT.mkdir()
cp={"39":str(Path(CP39).resolve()),"312":str(Path(CP312).resolve())}
cases=json.loads((H/"cases.json").read_text())
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")

def raw(label,p):
    (OUT/(label+".stdout")).write_bytes(p.stdout)
    (OUT/(label+".stderr")).write_bytes(p.stderr)
    (OUT/(label+".status")).write_text(str(p.returncode)+"\n")
    print(label,"exit",p.returncode,"stdout",p.stdout,
          "stderr",p.stderr[:16000],"stderr_B",len(p.stderr),"stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    return p

def triple(p): return p.returncode,p.stdout,p.stderr
def semantic(p): return p.returncode,p.stdout,p.stderr if p.returncode==0 else p.stderr.splitlines()[-1:]

def stdlib_info(tag):
    q=run([cp[tag],"-IBS","-c",
           "import json,sys,sysconfig,statistics,hashlib,pathlib; p=pathlib.Path(statistics.__file__).resolve(strict=True); print(json.dumps({'version':list(sys.version_info[:3]),'stdlib':str(pathlib.Path(sysconfig.get_path('stdlib')).resolve(strict=True)),'file':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))"],ROOT,env)
    assert q.returncode==0 and not q.stderr,q.stderr
    info=json.loads(q.stdout)
    assert info["version"]==([3,9,25] if tag=="39" else [3,12,13])
    root=Path(info["stdlib"])
    assert Path(info["file"])==(root/"statistics.py").resolve(strict=True)
    assert digest(root/"statistics.py")==info["sha256"]
    print("ACTUAL_ORACLE_STDLIB",tag,info,flush=True)
    return root,info

def source_receipt(root):
    # Byte-level source closure evidence (do not stage third-party site packages or interpreter caches).
    files={}
    for path in sorted(root.rglob("*.py")):
        rel=path.relative_to(root)
        if any(p in {"__pycache__","site-packages","dist-packages"} for p in rel.parts): continue
        files[rel.as_posix()]=digest(path)
    blob=json.dumps(files,sort_keys=True,separators=(",",":")).encode()
    return files,hashlib.sha256(blob).hexdigest()

def native_register(pe,manifest,label,names):
    manifest_data=json.loads(manifest.read_bytes())
    rows={m["name"]:m for m in manifest_data["modules"]}
    assert "__main__" in rows
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    prepares=[];register=[]
    for m in d["methods"]:
        method=m["method"]["name"]
        for i in (m.get("body") or {}).get("instructions",[]):
            t=i.get("target",{});name=t.get("name","")
            if name=="PrepareIntSubclass":
                assert t["owner"]=="RyuPy.Runtime.PyOps"
                prepares.append((method,i["offset"],t))
            if name.startswith("Register") and t.get("owner")=="RyuPy.Runtime.PyModules":
                register.append((method,i["offset"],t))
    print("STATS_ACTUAL_PE",label,digest(pe),"module_names",sorted(rows),
          "statistics_source", "statistics" in rows,"class_prepare",prepares,"register",register,flush=True)
    # Native success must actually construct the selected scalar class, not silently erase it.
    assert prepares and register
    if "statistics" in rows:
        print("ACTUAL_STATISTICS_SOURCE_ROW",label,rows["statistics"],flush=True)
    else:
        print("STATISTICS_NOT_A_COMPILED_SOURCE_ROW",label,flush=True)

def runtime_abi(pe,label):
    from contextlib import redirect_stdout
    import io
    reader=ROOT/"tests/validation/source_provenance/ci/pe_metadata.py"
    assert digest(reader)=="a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    old=sys.argv[:];sys.argv=[str(reader),str(pe)]
    try:
        with redirect_stdout(io.StringIO()): meta=runpy.run_path(str(reader))
    finally:sys.argv=old
    tables,string,sig=meta["tables"],meta["string"],meta["signature"]
    found=[]
    for i,row in enumerate(tables[2]):
        if (string(row[1]),string(row[2]))!=("PyOps","RyuPy.Runtime"):continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            if string(method[3])=="PrepareIntSubclass":
                assert method[2]&0x10
                found.append(sig(method[4]))
    assert found==["00021c0e1d1c"],found
    print("STATS_ACTUAL_RUNTIME_ABI",label,digest(pe),found,flush=True)
provenance.__globals__["verify_register"]=native_register
provenance.__globals__["verify_runtime_abi"]=runtime_abi

def oracles():
    refs={}
    infos={}
    for tag in ("39","312"):
        root,info=stdlib_info(tag)
        files,source_sha=source_receipt(root)
        assert files["statistics.py"]==info["sha256"]
        (OUT/("stdlib-"+tag+".json")).write_text(json.dumps(files,sort_keys=True,indent=2)+"\n")
        print("STDLIB_ORIGINAL_SOURCE_RECEIPT",tag,len(files),source_sha,flush=True)
        infos[tag]=(root,files,source_sha)
        for key,source in cases.items():
            with tempfile.TemporaryDirectory(prefix="stats-cp-",dir=os.environ["RUNNER_TEMP"]) as tmp:
                work=Path(tmp);entry=work/"entry.py";entry.write_text(source,encoding="utf-8",newline="\n")
                p=raw("cp"+tag+"-"+key,run([cp[tag],"-IBS",str(entry)],work,env,timeout=120))
                assert p.returncode==0 and p.stdout and not p.stderr
                assert entry.read_bytes()==source.encode()
                refs[tag,key]=p
    for key in cases:
        print("STATISTICS_CP_VERSION_CLASSIFICATION",key,
              "byte_exit_equal",triple(refs["39",key])==triple(refs["312",key]),flush=True)
    return refs,infos

def native_case(tag,key,refs,info):
    source=cases[key];root,original,source_sha=info;label=tag+"-"+key
    with tempfile.TemporaryDirectory(prefix="stats-native-",dir=os.environ["RUNNER_TEMP"]) as tmp:
        work=Path(tmp);src=work/"source";src.mkdir()
        entry=src/"entry.py";entry.write_text(source,encoding="utf-8",newline="\n")
        staged=src/"stdlib"
        shutil.copytree(root,staged,symlinks=False,ignore=shutil.ignore_patterns("__pycache__","site-packages","dist-packages"))
        files,staged_sha=source_receipt(staged)
        assert files==original and staged_sha==source_sha
        print("STATS_UNCHANGED_NATIVE_SOURCE",label,digest(entry),digest(staged/"statistics.py"),source_sha,flush=True)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        jits=[]
        for pic in ("0","1"):
            jits.append(raw("jit-"+label+"-pic"+pic,
                            run([CLI,"--native","run","-I",str(staged),str(entry)],ambient,dict(env,RYUPY_PIC=pic),timeout=300)))
        print("STATS_JIT_DIFF",label,
              [[triple(p)==triple(refs[t,key]) for t in ("39","312")] for p in jits],flush=True)
        build=raw("build-"+label,run([CLI,"--native","build","-I",str(staged),str(entry),"--onefile","-o",str(dest)],ambient,env,timeout=900))
        assert entry.read_bytes()==source.encode()
        assert source_receipt(staged)==(original,source_sha)
        assert source_receipt(root)==(original,source_sha)
        if build.returncode:
            files=list(dest.rglob("entry.dll"))+list(dest.rglob("*.ilc.rsp"))+list(dest.rglob("entry.onefile/entry"))
            first=re.search(rb"\[E\d+\] Error: [^\n]+",build.stderr)
            print("STATS_AOT_FAILURE_STAGE",label,"exit",build.returncode,
                  "first_diagnostic",first.group(0) if first else None,"actual_PE_ILC_launcher_paths",[str(x) for x in files],flush=True)
            if build.returncode==1 and first and not files:
                print("STATS_STATIC_UNSUPPORTED_NOT_COMPATIBLE",label,flush=True)
                return
            raise AssertionError(("unclassified failure: do not call it a static compatibility refusal",label,build.returncode,files))
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        receipt=provenance(dest,dist/"entry",RUNTIME_SHA,label,None)
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(payload(dist,bundle/"entry",src/"replay",env))
        print("STATS_NATIVE_ILC_ONEFILE",label,json.dumps(receipt,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();bin=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and not staged.exists() and list(moved.iterdir())==[bin]
        assert bin.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(bin)==receipt["launcher_sha256"]
        scratch=work/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=raw("moved-"+label,run([bin],ambient,clean,timeout=180))
        audit(bin,work,ambient,clean,lambda p:semantic(p)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[bin]
        print("STATS_ACTUAL_MOVED_DIFF",label,"CP39",triple(native)==triple(refs["39",key]),"CP312",triple(native)==triple(refs["312",key]),"same_jit_semantic",[semantic(native)==semantic(p) for p in jits],flush=True)

refs,infos=oracles()
failed=False
for tag in ("39","312"):
    for key in cases:
        try:native_case(tag,key,refs,infos[tag])
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print("STATS_DIAGNOSTIC_FAILURE",tag,key,repr(exc),flush=True)
            failed=True
assert not failed,"diagnostic incomplete"
print("STATS_DIAGNOSTIC_FINISHED_NOT_A_COMPATIBILITY_CLAIM",flush=True)
