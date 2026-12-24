"""v29 actual cache layout with disjoint sources and all original guards."""
import json,os,runpy,subprocess,sys,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
TESTS=ROOT/"tests"
old=runpy.run_path(str(ROOT/"tools/v27-deletion-combination/check.py"))
v=old["main"].__globals__
globals().update({k:v[k] for k in ("cn","dn","g","reader","receiver","sha","lock_case","write_graph","run_positive","registrations","callarg","audit_package_sites","check_slot","named_pe")})
cli,cp39,proof=v["cli"],v["cp39"],v["proof"]
runtime=g["runtime_sha"]
cache=runpy.run_path(str(ROOT/"tools/cached-layout-physical/check.py"))
extra=runpy.run_path(str(ROOT/"tools/cached-layout-extra/check.py"))
owner=runpy.run_path(str(ROOT/"tools/cached-layout-owner-proof/check.py"))
def combined():
    base=cache["CASES"]["cache_entry_dag"]["files"]["entry.py"]
    assert base.encode()==(TESTS/"e2e/phase3/m3_13_ordinary_mi_cached_entry.py").read_bytes()
    hard=cache["CASES"]["cache_hard_dag"]["files"]
    lock_case(hard,TESTS/"cases/ordinary_mi_cached_dictionary/cache_hard_dag")
    deletion=dn["CASES"]["straight_reinsert"];lock_case(deletion["files"],TESTS/"cases/ordinary_deletion_flow/straight_reinsert")
    pkg=g["probe"].CASES["attach_slot"];lock_case(pkg,TESTS/"cases/package_flow_receiver/attach_slot")
    files={n:body for n,body in pkg.items() if n!="entry.py"}
    files.update({"leaf.py":deletion["files"]["leaf.py"],"reader.py":deletion["files"]["entry.py"],
                  "lake/__init__.py":"first='old'\n","lake/child.py":"import lake\nlake.first='new'\nx=5\n",
                  "shapes.py":hard["shapes.py"],"cache_reader.py":hard["entry.py"],
                  "entry.py":base+"\nimport cache_reader\nimport reader\n"+pkg["entry.py"]+"from lake import first,child\nprint('named',first,child.x)\n"})
    def inspect(pe,data,src,phase,manifest):
        dn["actual_pe"](pe,reader,src,phase,"straight_reinsert")
        regs,seals,methods=registrations(data)
        assert regs["leaf"]["kind"]==regs["reader"]["kind"]==(1 if phase=="JIT" else 0),(phase,regs["leaf"],regs["reader"])
        assert set(regs)==cn["expected_modules"](files),(phase,regs)
        assert not any(callarg(i,"RegisterInstanceSourceLocated") for m in data["Methods"] for i in m["IL"])
        assert "leaf" not in seals and "reader" not in seals
        rows=[line.split() for line in subprocess.check_output(["dotnet",receiver,pe],cwd=src).decode().splitlines()]
        # The previous inspector knows old flow/hidden/annotation, not the new deletion opener.
        # Every excluded line is the already independently authenticated real deletion owner's RecordFlowStar.
        leaf=[r for r in rows if r[:2]==["RECORD","leaf"]]
        writes=[i for i in methods[regs["leaf"]["init"]]["IL"] if callarg(i,"RecordFlowStar")]
        assert len(leaf)==len(writes) and leaf and all(r[3].endswith(":"+regs["leaf"]["init"].split("::")[1].split("[")[0]) for r in leaf),(leaf,writes)
        old=[r for r in rows if r[:2]!=["RECORD","leaf"]]
        audit_package_sites(data,old,g["probe"].PACKAGE_SITES["attach_slot"],files,phase)
        check_slot(pe,reader,*g["probe"].SLOTS["attach_slot"])
        named_pe(data,phase)
        live=[]
        for m in data["Methods"]:
            for j,i in enumerate(m["IL"]):
                if j and callarg(i,"PrepareSiblingClass","PyOps") and m["IL"][j-1]["Op"]=="ldstr":
                    tag=m["IL"][j-1]["Arg"]
                    if isinstance(tag,str) and tag.startswith("@linked:@live:"):
                        live.append((m["Name"],tag))
        if phase=="JIT":
            assert not live,live
        else:
            rows=json.loads(manifest.read_text())
            assert {m["name"] for m in rows["modules"]}==set(regs)
            wanted={(regs[n]["init"],"@linked:@live:"+n+"#"+s) for n in ("__main__","shapes")
                    for s in ("Root","Left,"+n+"#Root","Right,"+n+"#Root","Join,"+n+"#Left,"+n+"#Right")}
            assert len(live)==len(wanted)==8 and set(live)==wanted,(phase,live,wanted)
        decoder=TESTS/"validation/source_provenance/ci/read_pe_decoder.py"
        p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
        assert p.returncode==0,p.stderr[-2000:]
        decoded=json.loads(p.stdout);assert decoded["sha256"]==sha(pe)
        desc=[]
        for m in decoded["methods"]:
            ins=(m.get("body") or {}).get("instructions",[])
            for j,i in enumerate(ins):
                target=i.get("target",{})
                if target.get("name")=="CaptureLinkedDescriptor":
                    assert target.get("owner")=="RyuPy.Runtime.PyOps" and target.get("signature_hex")=="00031c1c0e02",(phase,i)
                    desc.append((m["method"]["name"],i["offset"],[q.get("string") for q in ins[max(0,j-12):j] if isinstance(q.get("string"),str)]))
        expected={regs[n]["init"].split("::")[1].split("[")[0] for n in ("__main__","shapes")}
        if phase=="ILC":
            assert len(desc)==2 and {x[0] for x in desc}==expected and all("cached_property" in x[2] for x in desc),desc
        else:
            assert not desc,desc
        print("V29_REAL_DISJOINT_CACHE_AUTHORITY",phase,live,desc,flush=True)
    run_positive("combined",files,inspect,deletion["order"])

def run_old(checker,key):
    checker["check"]("new",key,str(cli),str(cp39),runtime)
def owner_controls():
    # Original owner proof: only origin may receive its actual Env / declaration context.
    # The v27 verifier additionally refuses new package/deletion receipts.
    original=g["pe_json"]
    def observe(pe,label,phase):
        data=original(pe,label,phase)
        assert not [(m["Name"],i["Arg"]) for m in data["Methods"] for i in m["IL"]
                  if callarg(i,"PrepareSiblingClass","PyOps") or callarg(i,"CaptureLinkedDescriptor","PyOps")],(label,phase)
        return data
    g["pe_json"]=observe
    try:g["recover_roles"]()
    finally:g["pe_json"]=original

def main():
    jobs={"combined_cache_sources":combined,"owner_controls":owner_controls}
    for key in ("parent_pollution","late_protocol","reflected_control","descriptor_hard_dag","empty_slots","fake_descriptor","mixed_plain"):
        jobs[key]=lambda key=key:run_old(cache,key)
    jobs["mixed_reflected"]=lambda:run_old(extra,"mixed_reflected")
    jobs["homonym"]=lambda:run_old(owner,"homonym_owner")
    bad=[]
    for name,fn in jobs.items():
        try:fn();print("V29_CROSS_PASS",name,flush=True)
        except Exception:traceback.print_exc();bad.append(name)
    print("V29_CROSS_FAILURES",bad,flush=True)
    assert not bad
if __name__=="__main__":main()
