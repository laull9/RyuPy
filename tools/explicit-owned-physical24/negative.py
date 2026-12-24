"""Negative compiler authority and old unsupported boundaries for the explicit option."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

valid="def outer(x):\n    def inner(): return x\n    return inner\n"
def run(cmd,wd,env,label):
    p=subprocess.run(cmd,cwd=wd,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=240)
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p

def exercise(cli):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    base=["--instance-module","plugin","--instance-owned-closures"]
    cases=[
        ("globals",{"plugin.py":"def outer(x):\n    def inner(): return globals()['x']\n    return inner\n"},"import plugin\n",base,True),
        ("class",{"plugin.py":valid+"class Other: pass\n"},"import plugin\n",base,True),
        ("typed",{"plugin.py":valid+"def typed(x:int)->int: return x\n"},"import plugin\n",base,True),
        ("lambda",{"plugin.py":valid+"make=lambda x:x\n"},"import plugin\n",base,True),
        ("yield",{"plugin.py":valid+"def gen(): yield 1\n"},"import plugin\n",base,True),
        ("async",{"plugin.py":valid+"async def later(): return 1\n"},"import plugin\n",base,True),
        ("local_annotation",{"plugin.py":"def outer(x):\n    def inner():\n        n:int=1\n        return x+n\n    return inner\n"},"import plugin\n",base,True),
        ("star",{"plugin.py":valid},"from plugin import *\n",base,True),
        ("package",{"plugin.py":valid,"p/__init__.py":""},"import p\nimport plugin\n",base,True),
        ("missing_module",{"plugin.py":valid},"print(1)\n",base,True),
        ("mixed_direct",{"plugin.py":valid},"import plugin\n",base+["--instance-direct-globals"],False),
        ("no_selection",{"plugin.py":valid},"import plugin\n",["--instance-owned-closures"],False),
    ]
    for name,files,source,flags,static in cases:
        with tempfile.TemporaryDirectory() as td:
            wd=Path(td)
            entry=wd/"entry.py";entry.write_text(source)
            modules=[]
            for fname,body in files.items():
                path=wd/fname
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(body)
                module=Path(fname).stem if not fname.endswith("/__init__.py") else fname.split("/")[0]
                modules.append({"module":module,"files":[]})
            resource=wd/"resources.json";resource.write_text(json.dumps({"schema_version":1,"modules":modules}))
            for mode in ("JIT","AOT"):
                out=wd/"out"
                command=[cli,"--native","run",entry,*flags] if mode=="JIT" else [cli,"--native","build",entry,"--onefile","-o",out,*flags,"--resources",resource]
                p=run(command,wd,env,name+" "+mode)
                assert p.returncode!=0 and (not static or b"E0100" in p.stdout+p.stderr),(name,mode)
                assert not list(out.rglob("*.dll")) and not (out/"entry.onefile"/"entry").exists()
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td)
        (wd/"plugin.py").write_text(valid)
        (wd/"other.py").write_text("value=1\n")
        entry=wd/"entry.py";entry.write_text("import plugin,other\n")
        resource=wd/"resources.json";resource.write_text('{"schema_version":1,"modules":[{"module":"plugin","files":[]}]}')
        out=wd/"out"
        p=run([cli,"--native","build",entry,"--onefile","-o",out,*base,"--resources",resource],wd,env,"incomplete_resource AOT")
        assert p.returncode!=0 and b"E0100" in p.stdout+p.stderr and "ExecutableRelative".encode() in p.stdout+p.stderr
        assert not list(out.rglob("*.dll"))
    print("EXPLICIT_OWNED_SCOPE_NEGATIVES_NO_PE",flush=True)
if __name__=="__main__":exercise(sys.argv[1])
