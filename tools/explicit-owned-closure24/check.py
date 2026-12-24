"""Exact accepted r3 diagnostic; no new runtime permission."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[2]
here=Path(__file__).resolve().parent
old=root/"tools/v16-static-globals24/check.py"
original=old.read_text()
a='    if sdk != "10.0.403":'
b='    if sdk != "10.0.404":'
assert original.count(a)==original.count("10.0.403")==1
adapted=original.replace(a,b)
assert adapted.replace(b,a)==original
checker=old.with_name("check_sdk404.py")
checker.write_text(adapted)
old_gate=runpy.run_path(str(checker))

def command(label,cmd,wd,env):
    p=subprocess.run(cmd,cwd=wd,env=env,capture_output=True,stdin=subprocess.DEVNULL,timeout=900)
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p
def main(cli,cp39,sha):
    files={name:(here/name).read_text() for name in ("plugin.py","ledger.py","typed.py")}
    assert "globals(" not in files["plugin.py"]
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    for name in ("success","retry"):
        source=(here/(name+".py")).read_text()
        old_gate["trial"]("original_"+name,Path(cli),cp39,sha,files,source)
        with tempfile.TemporaryDirectory() as tmp:
            wd=Path(tmp); entry=wd/"entry.py"
            entry.write_text(source)
            for fname,body in files.items():
                (wd/fname).write_text(body)
                print("SOURCE",name,fname,hashlib.sha256((wd/fname).read_bytes()).hexdigest(),flush=True)
            print("ENTRY",name,hashlib.sha256(entry.read_bytes()).hexdigest(),flush=True)
            cp=[command("CP"+str(i)+" "+name,[py,"-BS",entry],wd,env) for i,py in enumerate((cp39,sys.executable))]
            assert (cp[0].returncode,cp[0].stdout,cp[0].stderr)==(cp[1].returncode,cp[1].stdout,cp[1].stderr)==(0,cp[1].stdout,b"")
            command("OLD_EXPLICIT_JIT "+name,[cli,"--native","run",entry,"--instance-module","plugin"],wd,env)
            resource=wd/"resources.json"
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":Path(fname).stem,"files":[]} for fname in files]}))
            out=wd/"out"
            why=command("OLD_EXPLICIT_AOT "+name,[cli,"--native","build",entry,"--instance-module","plugin","--resources",resource,"--onefile","-o",out],wd,env)
            assert why.returncode!=0 and b"E0100" in why.stdout+why.stderr and "嵌套 def".encode() in why.stdout+why.stderr
            assert "缺少 ExecutableRelative".encode() not in why.stdout+why.stderr
            assert not list(out.rglob("*.dll")) and not (out/"entry.onefile"/"entry").exists()
            assert (wd/"entry.py").read_text()==source
            assert all((wd/f).read_text()==v for f,v in files.items())
            print("OLD_EXPLICIT_NESTED_STATIC_NO_PE",name,flush=True)
if __name__=="__main__":main(*sys.argv[1:])
