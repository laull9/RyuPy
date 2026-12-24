"""Exact v23 old role boundary before any returned-owner integration."""
import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
original=here.parent/"v16-static-globals24/check.py"
src=original.read_text()
assert src.count('    if sdk != "10.0.403":')==1
adapted=original.with_name("check_v23_sdk404.py")
adapted.write_text(src.replace('    if sdk != "10.0.403":','    if sdk != "10.0.404":'))
g=runpy.run_path(str(adapted))["trial"].__globals__
old_register=g["verify_register"]
def register(pe,manifest,label,names):
    old_register(pe,manifest,label,names)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert all(row["getter"] is not None and row["setter"] is not None for row in rows),(label,rows)
    decoder=here.parents[1]/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr
    decoded=json.loads(p.stdout)
    assert decoded["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    targets={(ins.get("target",{}).get("owner"),ins.get("target",{}).get("name")) for m in decoded["methods"] if m["body"] for ins in m["body"]["instructions"]}
    assert not any(owner=="RyuPy.Runtime.PyModules" and name in ("OpenAnnotationFlowStar","ImportAnnotationFlowStar","RecordFlowStar") for owner,name in targets)
    print("OLD_REAL_LEGACY_NO_FLOW_AUTHORITY",label,flush=True)
g["verify_register"]=register
seen={}
old_observe=g["observe"]
expected={
    "annotation_consumer":"annotation-mutated\nannotation-state True\ntyped 42\ncalls ('annotated', 'orders', 'open', 1) ('annotated', 'audit', 'open', 2) True\nmap-refused\ncells True True True\ncell ('annotated', 'retuned', 'last', 2) ('annotated', 'audit', 'last', 4)\n".encode(),
    "closure_only":b"cells 2 True\ndescriptor True\n",
}
def observe(cmd,work,env,prior,label):
    result=old_observe(cmd,work,env,prior,label)
    if label.endswith("-audit"):
        case,mode=label.removesuffix("-audit"),"audit"
    else:
        case,_,mode=label.rpartition(" ")
    assert case in expected and mode in ("CP312","CP39","JIT","OneFile","audit"),label
    assert mode not in seen.setdefault(case,set())
    seen[case].add(mode)
    if mode in ("JIT","OneFile","audit") or case=="closure_only":
        assert result==(0,expected[case],b""),(label,result)
    else:
        assert result[0]==0 and result[2]==b""
        assert result[1].startswith(b"annotation-mutated\nannotation-state True\ntyped 42\ncalls ('annotated', ")
        assert b"map True True True\n" in result[1] and b"map-refused" not in result[1]
    return result
g["observe"]=observe
def main(cli,cp39,sha):
    common={n:(here/n).read_text() for n in ("origin.py","relay.py","ledger.py","typed.py")}
    success=(here/"success.py").read_text()
    assert success.count("import origin\n")==1
    annotation=success.replace("import origin\n","import origin\nimport annotation_side\n")
    g["trial"]("annotation_consumer",Path(cli),cp39,sha,{**common,"annotation_side.py":(here/"annotation_side.py").read_text()},annotation)
    g["trial"]("closure_only",Path(cli),cp39,sha,{n:v for n,v in common.items() if n!="typed.py"},(here/"closure_only.py").read_text())
    assert seen=={case:{"CP312","CP39","JIT","OneFile","audit"} for case in expected},seen
    print("V23_OLD_REAL_ROLE_BASELINE_COMPLETE",seen,flush=True)
if __name__=="__main__": main(*sys.argv[1:])
