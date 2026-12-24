"""Explicitly discovered but unproved source boundary; preserve actual Legacy result."""
import json
import runpy
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
fixture=here.parents[1]/"tests/fixtures/native_discovered_owner_flow"
old=here.parent/"v16-static-globals24/check.py"
original=old.read_text()
def one(src,old,new):
    assert src.count(old)==1,old
    return src.replace(old,new)
a='    if sdk != "10.0.403":'
b='    if sdk != "10.0.404":'
adapted=one(original,a,b)
adapted=one(adapted,"def trial(label,cli,cp39,runtime_sha,files,source):","def trial(label,cli,cp39,runtime_sha,files,source,flags=()):")
adapted=one(adapted,'jit=observe([cli,"--native","run",entry],src,env,None,label+" JIT")','jit=observe([cli,"--native","run",entry,*flags],src,env,None,label+" JIT")')
adapted=one(adapted,'build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest],','''extra=list(flags)
        if "--discover-owned-closures" in extra:
            resource=src/"resources.json"
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":Path(name).stem,"files":[]} for name in files]}))
            extra.extend(["--resources",resource])
        build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest,*extra],''')
checker=old.with_name("check_discover_sdk404.py");checker.write_text(adapted)
ns=runpy.run_path(str(checker))
g=ns["trial"].__globals__
original_register=g["verify_register"]
def register(pe,manifest,label,names):
    original_register(pe,manifest,label,names)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert all(row["getter"] is not None and row["setter"] is not None for row in rows), (label,rows)
    print("NO_DISCOVERED_OWNER_REAL_LEGACY",label,flush=True)
g["verify_register"]=register
original_observe=g["observe"]
expected={
  "success": "0 b\"typed 42\\ncalls ('old', 'orders', 'open', 1) ('old', 'audit', 'open', 2) True\\nmap-refused\\ncells True True True\\ncell ('old', 'retuned', 'last', 2) ('old', 'audit', 'last', 4)\\n\" b''",
  "retry": "0 b\"failed 1\\nold ('old', 'retained', 'open', 1)\\nold-map-refused\\nretry-refused ('old', 'retained', 'still', 2)\\n\" b''",
  "opaque_case": "0 b\"call ('old', 'orders', 'open', 1) True\\nopaque-refused\\n\" b''",
  "ambiguous": "0 b\"call ('old', 'orders', 'open', 1)\\nambiguous-refused\\n\" b''",
  "closure_only": "0 b'cells 2 True\\ndescriptor True\\n' b''"
}
def observe(cmd,work,env,prior,label):
    result=original_observe(cmd,work,env,prior,label)
    if label.endswith("-audit"):
        name, mode = label.removesuffix("-audit"), "audit"
    else:
        name, _, mode = label.rpartition(" ")
    if mode in ("JIT","OneFile","audit"):
        case=name.removeprefix("flow_old_").removeprefix("flow_discover_")
        if case=="callable_write": case="success"
        assert case in expected
        assert f"{result[0]} {result[1]!r} {result[2]!r}"==expected[case],(label,result,expected[case])
    return result
g["observe"]=observe
def main(cli,cp39,sha):
    common=("origin.py","relay.py","ledger.py","typed.py")
    rows=[
        ("flow_old_success",common,"success",[]),
        ("flow_old_retry",common,"retry",[]),
        ("flow_discover_opaque_case",("origin.py","relay.py","ledger.py","opaque.py"),"opaque_case",["--discover-owned-closures"]),
        ("flow_discover_ambiguous",common+("other.py",),"ambiguous",["--discover-owned-closures"]),
        ("flow_discover_closure_only",("origin.py","relay.py","ledger.py"),"closure_only",["--discover-owned-closures"]),
        ("flow_discover_callable_write",common,"success",["--discover-owned-closures"]),
    ]
    for label,names,name,flags in rows:
        files={fname:(fixture/fname).read_text() for fname in names}
        source=(fixture/(name+".py")).read_text()
        if label.endswith("callable_write"):
            old='    print("map",mapping is origin.__dict__,mapping is second.__globals__,mapping is first.__globals__)'
            # Deliberately callable-valued write inside the actual dictionary-success arm.
            source=one(source,old,old+'\n    mapping["open_ticket"]=first')
        g["trial"](label,Path(cli),cp39,sha,files,source,flags)
    print("OLD_DEFAULT_AND_UNPROVED_DISCOVERY_MOVED_BOUNDARIES",flush=True)
if __name__=="__main__":main(*sys.argv[1:])
