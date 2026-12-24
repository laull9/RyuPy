"""One independent combined physical control; original v37 hard source bytes remain intact."""
import copy,hashlib,json,runpy,subprocess,sys
from pathlib import Path

root=Path.cwd()
gate=root/"tests/validation/linked_property_setter_gate/check.py"
case_root=root/"tests/cases/ordinary_mi_property_setter/property_hard_dag"
checker=runpy.run_path(str(gate))
check=checker["check"]
original=checker["CASES"]["property_hard_dag"]
for name,blob in (("entry.py","29cc7f8199afdbd282bc544194f082a418dab99a"),("shapes.py","de84c15c0e7a467e82b71a433381a0dba4903248")):
    path=case_root/name
    assert subprocess.check_output(["git","hash-object",str(path)],cwd=root,text=True).strip()==blob
    assert path.read_bytes()==original["files"][name].encode("utf-8")
    print("V38_ORIGINAL_PROPERTY_BYTES",name,blob,hashlib.sha256(path.read_bytes()).hexdigest(),flush=True)

tail="""
import io
import logging
import warnings
sink = io.StringIO()
warning_logger = logging.getLogger("py.warnings")
warning_logger.propagate = False
warning_stream = logging.StreamHandler(sink)
warning_logger.addHandler(warning_stream)
warnings.simplefilter("always")
with warnings.catch_warnings(record=True) as recorded:
    warnings.warn("recorded property", stacklevel=1000000)
    logging.captureWarnings(True)
    a.value=11
    warnings.warn("captured setter", stacklevel=1000000)
    print("property in capture",a.previous,a.current,b.value,Root.current is Root.value,Root.previous.fset is None,len(recorded),str(recorded[0].message))
with warnings.catch_warnings(record=True) as restored:
    logging.captureWarnings(True)
    warnings.warn("restored record",stacklevel=1000000)
    print("context restored",len(restored),str(restored[0].message))
logging.captureWarnings(False)
logging.captureWarnings(True)
a.value=13
warnings.warn("new capture",stacklevel=1000000)
logging.captureWarnings(False)
print("final property",a.previous,a.current,b.value,Root.previous is not Root.value,warning_logger.handlers[0] is warning_stream)
print("combined stream",repr(sink.getvalue()))
"""
cross=copy.deepcopy(original)
cross["files"]["entry.py"]+=tail
key="property_capture_cross"
check.__globals__["CASES"][key]=cross
base_verify=checker["verify_register"]
def verify(pe,manifest,label,names):
    base_verify(pe,manifest,label,names)
    decoder=root/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr[-1000:]
    decoded=json.loads(p.stdout)
    assert decoded["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    sites={}
    for m in decoded["methods"]:
        seq=(m.get("body") or {}).get("instructions",[])
        for i,x in enumerate(seq):
            name=x.get("string")
            if x.get("opcode")!="0x72" or name not in ("logging","warnings","captureWarnings"): continue
            following=seq[i+1:i+12]
            calls=[q.get("target",{}) for q in following if q.get("opcode") in ("0x28","0x6f")]
            sites.setdefault(name,[]).append((m["method"]["name"],x["offset"],calls))
    for n in ("logging","warnings"):
        assert any(any(t.get("owner")=="RyuPy.Runtime.PyModules" and t.get("name")=="Import" for t in calls) for _,_,calls in sites.get(n,[])),(n,sites)
    assert any(any(t.get("owner","").startswith("RyuPy.Runtime.") and ("GetAttr" in t.get("name","") or "Method" in t.get("name","")) for t in calls) for _,_,calls in sites.get("captureWarnings",[])),sites
    print("V38_ACTUAL_CAPTURE_CALL_SITES",sites,flush=True)
checker["provenance"].__globals__["verify_register"]=verify
cli,cp39,runtime_sha=sys.argv[1:]
check("v38",key,str(Path(cli).resolve()),cp39,runtime_sha)
print("V38_EXACT_PROPERTY_CAPTURE_PHYSICAL_PASS",flush=True)
