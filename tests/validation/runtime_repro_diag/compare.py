"""只复现旧perf的真实Runtime build和元数据，绝不启动计时试验。"""
import hashlib,json,pathlib,shutil,subprocess,sys
P=pathlib.Path
repo,old,audit,receipts,previous=map(lambda s:P(s).resolve(),sys.argv[1:])
receipts.mkdir()
expected=json.loads(previous.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(root,*args):return subprocess.check_output(["git",*args],cwd=root,text=True).strip()
assert git(old,"rev-parse","HEAD")=="c1e8d85892e79cfb02b8fee825aa9915e8143b66"
assert git(repo,"rev-parse","HEAD")=="d07eec787fd2b38448407b952bbc208dc3eeb78a"
assert git(old,"rev-parse","HEAD:runtime")==git(repo,"rev-parse","HEAD:runtime")
assert not git(repo,"diff","c1e8d85892e79cfb02b8fee825aa9915e8143b66","d07eec787fd2b38448407b952bbc208dc3eeb78a","--","runtime","Cargo.lock")
print("RUNTIME_SOURCE_TREE",git(repo,"rev-parse","HEAD:runtime"),flush=True)
data={}
for role,root in [("C",old),("R",repo)]:
    payload,=list((root/"target/release/build").glob("ryupy-driver-*/out/runtime_payload.rs"))
    decl,=[x for x in payload.read_text().splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
    assert runtime.resolve()==(payload.parent/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll").resolve()
    sums=sorted({item["runtime"] for key,item in expected.items() if key.startswith(role+"|")})
    d=json.loads(subprocess.check_output(["dotnet",str(audit),str(runtime)]))
    assert d["Sha"]==sha(runtime)
    (receipts/(role+".json")).write_text(json.dumps(d,indent=2))
    shutil.copy2(runtime,receipts/(role+".dll"))
    print("ACTUAL_EMBEDDED_RUNTIME",role,d["Sha"],"PRIOR_ILC",sums,"REPRODUCED",sums==[d["Sha"]],flush=True)
    print("ACTUAL_ASSEMBLY",role,d["Mvid"],d["Metadata"],d["Version"],[x for x in d["Attributes"] if x["Value"] is not None],flush=True)
    for x in d["Debug"]:
        if "Documents" in x:
            print("ACTUAL_PDB",role,len(x["Documents"]),x["Documents"][:3],[v for v in x["Custom"] if v["SourceLink"] is not None],flush=True)
        else:print("ACTUAL_PE_DEBUG",role,x,flush=True)
    data[role]=d
a,b=data["C"],data["R"]
am={m["Token"]:m for m in a["Methods"]};bm={m["Token"]:m for m in b["Methods"]}
changed=[k for k in sorted(set(am)|set(bm)) if am.get(k)!=bm.get(k)]
print("ACTUAL_METHOD_METADATA_IL",len(am),len(bm),"equal",not changed,"changed",len(changed),"sample",changed[:10],flush=True)
ad,=[x["Documents"] for x in a["Debug"] if "Documents" in x];bd,=[x["Documents"] for x in b["Debug"] if "Documents" in x]
print("ACTUAL_DOC_COUNTS",len(ad),len(bd),"content_hash_multiset_equal",sorted(x["Hash"] for x in ad)==sorted(x["Hash"] for x in bd),flush=True)
print("ACTUAL_DOC_FIRST_DIFF",next(((x,y) for x,y in zip(ad,bd) if x!=y),None),flush=True)
rawa=(receipts/"C.dll").read_bytes();rawb=(receipts/"R.dll").read_bytes()
print("ACTUAL_DLL_BYTE_DIFF",len(rawa),len(rawb),"common_region_different",sum(x!=y for x,y in zip(rawa,rawb)),flush=True)
print("COMPLETE_RUNTIME_REPRO_DIAGNOSIS_NO_TIMING",flush=True)
