"""Last two unexecuted v30 arms only; existing old, owner and wheel raw retained."""
import os,runpy,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
s=runpy.run_path(str(ROOT/"tools/v30-wheel-combination/supplement.py"))
q=s["main"].__globals__;W,G=q["W"],q["G"]
def original_aot_only():
    case,src,site,anchor,files,a,req,legacy=q["setup"]("original_aot_missing")
    graph=G["graph_files"](True);G["write_graph"](src,graph);entry=src/"entry.py"
    ds=[];bad=[]
    for arm,cmd in G["arm_commands"](entry,site,anchor,req,legacy,src).items():
        out=src/(arm+"-out")
        r=W["invoke"](cmd,src,W["env"],300)
        print("V30_LAST_ORIGINAL_AOT",arm,W["receipt"](r),flush=True)
        q["G"]["absent"](out)
        # The actual OLD v29 baseline emitted this C3 diagnostic, not the JIT reader-star diagnostic.
        if not (r.returncode==1 and not r.stdout and b"entry.py:1:1" in r.stderr
                and "普通多继承C3当前仅支持Legacy JIT；NativeAOT尚未验证".encode() in r.stderr):bad.append(arm)
        ds.append(r.stderr)
    assert not bad and len(ds)==2 and ds[0]==ds[1],bad
    assert all((src/n).read_bytes()==b.encode() for n,b in graph.items())
    q["shutil"].rmtree(src)
    print("V30_LAST_OLD_C3_ACTUAL_NEW_AOT_SAME_STATIC_BOUNDARY",flush=True)

def actual_hardnamed():
    # The old-v29 and v30 already proved that include can preserve a named fallback without CP parity.
    # This distinct minimal graph runs true AOT in all three arms; no cache/deletion/owner protocol is sought.
    def jit_scope(src,entry,site,anchor,oracle,label,expect_static=None):
        expected=oracle.stdout.replace(b"named new 5\n",b"named old 5\n")
        results=[]
        for tag,exe in (("old-v29",q["old_cli"]),("v30",q["cli"])):
            cache=src/"__pycache__"
            if cache.exists():q["shutil"].rmtree(cache)
            r=W["invoke"]([exe,"--native","run",entry,"-I",site,"--include-module",anchor],src)
            print("V30_LAST_HARDNAMED_JIT",tag,W["receipt"](r),flush=True)
            assert r.returncode==0 and not r.stderr and r.stdout in (oracle.stdout,expected),W["receipt"](r)
            results.append(r)
        assert W["eq"](*results)
    q["jit_pair"]=jit_scope
    assert q["candidate"]("hard_named"),"actual selected resource/ordinary hard graph did not emit"
    print("V30_LAST_HARDNAMED_THREE_MOVED",flush=True)
mode=os.environ["V30_LAST_MODE"]
if mode=="old-boundary":original_aot_only()
elif mode=="reachable":actual_hardnamed()
else:raise AssertionError(mode)
