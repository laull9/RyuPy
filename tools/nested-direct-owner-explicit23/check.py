
"""原显式实例AOT未授权嵌套def；默认新owner不改变显式ABI。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

files={"ledger.py":"epoch=0\nsaved=None\ndef handshake():\n    global epoch\n    epoch=epoch+1\n    if epoch==1:\n        raise ValueError(\"transient plugin registration\")\n","typed.py":"def bump(value:int)->int:\n    return value+1\n","plugin.py":"import ledger\nfrom functools import update_wrapper\nversion=\"staged\" if ledger.epoch==0 else \"active\"\ndef canonical(event): return event\ndef register(prefix):\n    state={\"count\":0}\n    def dispatch(event):\n        state[\"count\"]=state[\"count\"]+1\n        return version,prefix,event,state[\"count\"]\n    return update_wrapper(dispatch,canonical)\ncallback=register(\"orders\")\ndef expose(): return callback\nnamespace=globals()\n","entry.py":"from plugin import expose\nimport plugin\nfrom typed import bump\none=expose()\ntwo=plugin.register(\"audit\")\nprint(\"events\",one(\"open\"),one(\"tick\"),two(\"open\"),bump(41))\nprint(\"owners\",expose.__globals__ is plugin.namespace,one.__globals__ is two.__globals__,two.__globals__ is plugin.__dict__)\none.__globals__[\"version\"]=\"changed\"\nprint(\"live\",one(\"done\"),two(\"done\"))\n"}
def run(cmd,cwd,env):
    p=subprocess.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=180)
    print(cmd[0],p.returncode,p.stdout,p.stderr,flush=True)
    return p
if __name__=="__main__":
    cli,cp39,runtime_sha=sys.argv[1:]
    print("actual cli",hashlib.sha256(Path(cli).read_bytes()).hexdigest(),"runtime",runtime_sha,flush=True)
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp); entry=root/"entry.py"
        for name,body in files.items():
            (root/name).write_text(body,encoding="utf8")
            print("SOURCE",name,hashlib.sha256((root/name).read_bytes()).hexdigest(),flush=True)
        cp=[run([py,"-BS",entry],root,env) for py in (cp39,sys.executable)]
        assert (cp[0].returncode,cp[0].stdout,cp[0].stderr)==(cp[1].returncode,cp[1].stdout,cp[1].stderr)==(0,cp[1].stdout,b"")
        flags=["--instance-module","plugin","--instance-direct-globals"]
        jit=run([cli,"--native","run",entry,*flags],root,env)
        assert (jit.returncode,jit.stdout,jit.stderr)==(0,cp[1].stdout,b"")
        # 真实封闭图的所有硬源位置都提供；不借缺ledger/typed锚提前满足guard。
        resource=root/"resources.json"
        resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":m,"files":[]} for m in ("plugin","ledger","typed")]}))
        out=root/"out"
        p=run([cli,"--native","build",entry,"--onefile","-o",out,*flags,"--resources",resource],root,env)
        assert p.returncode!=0 and b"E0100" in p.stderr+p.stdout and "嵌套 def".encode() in p.stderr+p.stdout
        assert "缺少 ExecutableRelative".encode() not in p.stderr+p.stdout
        assert not list(out.rglob("*.dll")) and not (out/"entry.onefile"/"entry").exists()
        assert all((root/n).read_text()==v for n,v in files.items())
        print("EXPLICIT_OLD_NESTED_BOUNDARY_NO_PE",flush=True)
