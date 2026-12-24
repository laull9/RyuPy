"""Actual v39 baseline: ordinary explicit receiver relay graphs, no new ownership."""
import hashlib,json,os,re,runpy,subprocess,sys,tempfile,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tests/validation/hybrid_native_owner_demand"))
old=runpy.run_path(str(ROOT/"tests/validation/hybrid_native_owner_demand/check.py"))
old_main=old["main"]; old_defs=old_main.__globals__
# Preserve exact existing flat and negative graph source bytes.
old_defs["CASES"]={k:old["CASES"][k] for k in (
    "a_no_globals_explicit","new_publisher_late_retry","new_publisher_active_source",
    "no_hard_source","static_class_consumer")}
CLI,CP39,CP312,PE,PROBE=map(lambda p:Path(p).resolve(),sys.argv[1:6])
assert subprocess.check_output([CP39,"-V"]).strip()==b"Python 3.9.25"
assert subprocess.check_output([CP312,"-V"]).strip()==b"Python 3.12.13"

CASES={
 "relay_chain": {
  "leaf.py":"""print('leaf')
payload=['same']
tag='leaf'
__all__=['payload','tag']
def own():
    return payload
""",
  "relay.py":"""print('relay')
tag=None
from leaf import *
extra=7
__all__=['extra','payload','tag']
def own():
    return payload
""",
  "sink.py":"""print('sink')
tag='old'
from relay import *
def result():
    return payload,extra,tag
""",
  "entry.py":"""import sink,relay,leaf
answer=sink.result()
print(answer[0] is leaf.payload, relay.own() is leaf.own(), answer[1],answer[2])
import relay as warm
print(warm is relay)
"""
 },
 "relay_diamond": {
  "origin.py":"""print('origin')
payload=['shared']
tag='origin'
def own():
    return payload
""",
  "left.py":"""print('left')
from origin import *
tag='left'
lvalue=1
__all__=['payload','tag','lvalue']
def left_value():
    return lvalue
""",
  "right.py":"""print('right')
from origin import *
tag='right'
rvalue=2
__all__=('payload','tag','rvalue')
def right_value():
    return rvalue
""",
  "terminal.py":"""print('terminal')
from left import *
from right import *
from left import *
def result():
    return payload,tag,lvalue,rvalue
""",
  "entry.py":"""import origin
saved=origin
origin.payload.append('warm')
import terminal,left,right
answer=terminal.result()
print(answer[0] is saved.payload, left.payload is right.payload, answer[0],answer[1:])
print([k for k in terminal.__dict__ if not k.startswith('_')])
"""
 },
 "relay_retry_fails_midway": {
  "journal.py":"""attempts=[]
def remember(label, value):
    attempts.append((label,value))
""",
  "upstream.py":"""print('upstream loaded')
payload=['live']
head=1
__all__=['payload','head']
def own():
    return payload
""",
  "late.py":"""print('late loaded')
first='written'
ending='done'
__all__=['first',23,'ending']
def own():
    return ending
""",
  "relay.py":"""import journal
journal.remember('relay',globals())
from upstream import *
from late import *
__all__=['payload','head','first','ending']
def own():
    return payload
""",
  "sink.py":"""import journal
journal.remember('sink',globals())
from relay import *
def result():
    return payload,first,ending
""",
  "entry.py":"""import sys,journal
try:
    import sink
except TypeError:
    print('type failed','sink' in sys.modules,'relay' in sys.modules,len(journal.attempts))
    d=journal.attempts[1][1]
    print('prefix',d['head'],d['first'],'ending' in d,'payload' in journal.attempts[0][1])
import upstream,late
before=upstream
late.__all__=['first','missing','ending']
try:
    import sink
except AttributeError:
    print('missing failed','sink' in sys.modules,'relay' in sys.modules,len(journal.attempts),journal.attempts[3][1]['first'])
late.__all__=('first','ending')
import sink,relay
answer=sink.result()
print('retry',len(journal.attempts),answer[0] is before.payload, answer[1:],sys.modules['upstream'] is before)
print(journal.attempts[1][1] is not relay.__dict__, journal.attempts[3][1] is not relay.__dict__,journal.attempts[0][1] is not sink.__dict__)
"""
 },
 "downstream_retry_relay_warm": {
  "journal.py":"""attempts=[]
def remember(label,value):
    attempts.append((label,value))
""",
  "origin.py":"""print('origin loaded')
payload=['same']
def own():
    return payload
""",
  "relay.py":"""import journal
journal.remember('relay',globals())
from origin import *
first=11
last=13
__all__=['payload','first',23,'last']
def own_relay():
    return payload
""",
  "consumer.py":"""import journal
journal.remember('consumer',globals())
from relay import *
def result():
    return payload,first,last
""",
  "entry.py":"""import sys,journal
try:
    import consumer
except TypeError:
    print('consumer failed','consumer' in sys.modules,'relay' in sys.modules,len(journal.attempts))
    d=journal.attempts[0][1]
    print('prefix',d['first'],'last' in d)
import relay,origin
saved=relay
relay.__all__=['first','payload','last']
import consumer
answer=consumer.result()
print('warm',saved is relay,relay is sys.modules['relay'],answer[0] is origin.payload,answer[1:],len(journal.attempts))
print(journal.attempts[0][1] is not consumer.__dict__,journal.attempts[1][1] is relay.__dict__)
"""
 },
 "named_cycle": {
  "base.py":"token='base'\nimport sink\ndef own():\n    return token\n",
  "relay.py":"from base import *\ndef own():\n    return token\n",
  "sink.py":"from relay import *\ndef result():\n    return token\n",
  "entry.py":"import sink,relay,base\nprint(sink.result(),relay.own(),base.own())\n"
 },
 "relative_package": {
  "door/__init__.py":"",
  "door/leaf.py":"value=5\ndef own():\n    return value\n",
  "door/relay.py":"from .leaf import *\ndef own():\n    return value\n",
  "door/sink.py":"from .relay import *\ndef result():\n    return value\n",
  "entry.py":"from door import sink\nprint(sink.result())\n"
 },
 "external_hard": {
  "origin.py":"token='outside'\ndef own():\n    return token\n",
  "relay.py":"from origin import *\ndef own():\n    return token\n",
  "sink.py":"from relay import *\ndef result():\n    return token\n",
  "entry.py":"import sink\nprint(sink.result())\n"
 }
}
# The all-import graph is acyclic in the first four inputs. named_cycle has a
# real reentry via ordinary import of the active sink, not an active star read.
def run(cmd,w,env=None):
    p=subprocess.run(list(map(str,cmd)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def classify(r,pe):
    if r[0]==1 and not pe and re.search(rb"\[E\d{4}\] Error",r[2]):
        return "STATIC_REFUSAL"
    return "UNEXPECTED"
def main():
    failures=[];results={}
    for name,files in CASES.items():
        try:
            with tempfile.TemporaryDirectory(prefix="ryu-v39-relay-") as temp:
                w=Path(temp);src=w/name;src.mkdir();external=w/"outside";external.mkdir()
                locations={}
                for path,body in files.items():
                    place=external if name=="external_hard" and path=="origin.py" else src
                    dest=place/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(body)
                    locations[path]=dest
                entry=src/"entry.py";paths=["-I",external] if name=="external_hard" else []
                env=dict(os.environ);env.pop("PYTHONPATH",None)
                if paths:env["PYTHONPATH"]=str(external)
                cp=[run([p,"-BS",entry],w,env) for p in (CP39,CP312)]
                print("V39_RELAY_CP_RAW",name,cp,{k:digest(v) for k,v in locations.items()},flush=True)
                assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],cp
                flag=["--experimental-native-star-receiver"]
                # Driver observer reproduces source graph independently of the CLI,
                # except external roots (observer's original interface has no -I).
                if not paths:
                    jp=old_defs["actual_plan"](PROBE,entry,w,False,True)
                else:jp=None
                jit=run([CLI,"--native",*flag,"run",entry,*paths],w)
                jit_pe=list((src/"__pycache__").rglob("*.dll"))
                print("V39_RELAY_JIT_RAW",name,jit,"actual_PE_count",len(jit_pe),flush=True)
                j=classify(jit,jit_pe)
                out=w/"build"
                aot=run([CLI,"--native",*flag,"build",entry,"--onefile",*paths,"-o",out],w)
                aot_pe=list(out.rglob("entry.dll"));ilc=list(out.rglob("*.ilc.rsp"))
                print("V39_RELAY_AOT_RAW",name,aot,"actual_PE_count",len(aot_pe),"actual_ILC_count",len(ilc),flush=True)
                a=classify(aot,aot_pe+ilc)
                if not paths and a=="STATIC_REFUSAL":
                    ap=old_defs["actual_plan"](PROBE,entry,w,True,True)
                else:ap=None
                # A successful native result would be a new finding, not a
                # forced pass. This is baseline classification only.
                assert j==a=="STATIC_REFUSAL",(j,a)
                assert all("普通动态星号缺少真实封闭接收站点或源实例资格".encode() in r[2] for r in (jit,aot)),(jit,aot)
                assert not (out/"entry.onefile/entry").exists()
                assert all(locations[k].read_bytes()==v.encode() for k,v in files.items())
                results[name]=dict(jit=j,aot=a,actual_jit_roles=jp.get("modules") if jp else None,
                                   actual_aot_roles=ap.get("modules") if ap else None,source_sha={k:digest(v) for k,v in locations.items()})
        except Exception:
            traceback.print_exc();failures.append(name)
    print("V39_RELAY_BASELINE_NOT_SUPPORT",json.dumps(results,ensure_ascii=False,sort_keys=True),"FAILURES",failures,flush=True)
    try:old_main()
    except Exception:
        traceback.print_exc();failures.append("old-flat-and-guards")
    print("V39_RELAY_ACTUAL_COMPLETE",failures,flush=True)
    assert not failures,failures
if __name__=="__main__":main()
