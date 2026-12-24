"""Actual v24 file-role behavior and old ordinary alias guard."""
import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
fixture=here.parents[1]/"tests/fixtures/native_discovered_owner_flow"
alias_fixture=here.parents[1]/"tests/cases/flow_alias/ordinary_flow_alias"
namespace=runpy.run_path(str(here/"old_boundaries.py"))
g=namespace["g"]
expected=namespace["expected"]
annotation_native=b"annotation-mutated\nannotation-state True\ntyped 42\ncalls ('annotated', 'orders', 'open', 1) ('annotated', 'audit', 'open', 2) True\nmap-refused\ncells True True True\ncell ('annotated', 'retuned', 'last', 2) ('annotated', 'audit', 'last', 4)\n"
hidden_native=annotation_native.replace(b"annotation-state True\n",b"")
alias_native=b"before 4\nafter 11\n"
for name,output in (("annotation_consumer",annotation_native),("annotation_hidden_consumer",hidden_native),("alias",alias_native)):
    expected[name]=f"0 {output!r} b''"
old_register=g["verify_register"]
def register(pe,manifest,label,names):
    old_register(pe,manifest,label,names)
    decoder=here.parents[1]/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr
    decoded=json.loads(p.stdout)
    assert decoded["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    rows=json.loads(manifest.read_bytes())["modules"]
    assert all(row["getter"] is not None and row["setter"] is not None for row in rows)
    flow=[(m["method"]["name"],i,ins["target"]["name"]) for m in decoded["methods"] if m["body"] for i,ins in enumerate(m["body"]["instructions"])
          if ins.get("target",{}).get("owner")=="RyuPy.Runtime.PyModules" and "FlowStar" in ins["target"]["name"]]
    if label=="flow_old_alias":
        assert {"OpenFlowStar","RecordFlowStar","ImportFlowStar"}<={name for _,_,name in flow},flow
        assert not any("Annotation" in name or "Hidden" in name for _,_,name in flow),flow
    else:
        assert not flow,flow
    print("V24_ACTUAL_FLOW_ROLE_LEDGER",label,flow,flush=True)
g["verify_register"]=register
old_observe=g["observe"]
seen={}
def observe(cmd,work,env,prior,label):
    result=old_observe(cmd,work,env,prior,label)
    if label.endswith("-audit"):
        name,mode=label.removesuffix("-audit"),"audit"
    else:
        name,_,mode=label.rpartition(" ")
    case=name.removeprefix("flow_old_").removeprefix("flow_discover_")
    assert case in ("annotation_consumer","annotation_hidden_consumer","alias") and mode in ("CP312","CP39","JIT","OneFile","audit"),label
    assert mode not in seen.setdefault(case,set())
    seen[case].add(mode)
    if mode in ("CP312","CP39"):
        if case=="alias":
            assert result==(0,alias_native,b""),(label,result)
        else:
            prefix=b"annotation-mutated\n"+(b"" if case=="annotation_hidden_consumer" else b"annotation-state True\n")
            assert result[0]==0 and result[2]==b"" and result[1].startswith(prefix+b"typed 42\ncalls ('annotated', ")
            assert b"map True True True\n" in result[1] and b"map-refused" not in result[1]
    return result
g["observe"]=observe
def main(cli,cp39,sha):
    common={n:(fixture/n).read_text() for n in ("origin.py","relay.py","ledger.py","typed.py")}
    for case,side in (("annotation_consumer","annotation_side.py"),("annotation_hidden_consumer","annotation_hidden.py")):
        files={**common,side:(fixture/side).read_text()}
        g["trial"]("flow_discover_"+case,Path(cli),cp39,sha,files,(fixture/(case+".py")).read_text(),["--discover-owned-closures"])
    files={n:(alias_fixture/n).read_text() for n in ("initial.py","origin.py")}
    g["trial"]("flow_old_alias",Path(cli),cp39,sha,files,(alias_fixture/"entry.py").read_text(),[])
    assert seen=={case:{"CP312","CP39","JIT","OneFile","audit"} for case in ("annotation_consumer","annotation_hidden_consumer","alias")},seen
    print("V24_NO_ROLE_BORROWING_REAL_PUBLISHED",seen,flush=True)
if __name__=="__main__": main(*sys.argv[1:])
