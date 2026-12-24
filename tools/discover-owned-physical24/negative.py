import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
cli=sys.argv[1]
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
with tempfile.TemporaryDirectory() as td:
    wd=Path(td)
    (wd/"origin.py").write_text("ns=globals()\ndef make(x):\n    def inner(): return x\n    return inner\n")
    entry=wd/"entry.py";entry.write_text("import origin\nprint(origin.make(2)())\n")
    resource=wd/"resources.json";resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":"origin","files":[]}]}))
    for flags,want in [
        (["--discover-owned-closures"],b"E0100"),
        (["--discover-owned-closures","--instance-module","origin"],b"--discover-owned-closures"),
        (["--discover-owned-closures","--instance-owned-closures"],b"--instance-owned-closures"),
    ]:
        for mode in ("JIT","AOT"):
            out=wd/"out"
            cmd=[cli,"--native","run",entry,*flags] if mode=="JIT" else [cli,"--native","build",entry,"--onefile","-o",out,*flags,"--resources",resource]
            p=subprocess.run(cmd,cwd=wd,env=env,capture_output=True,timeout=240)
            print("NO_CROSS_AUTHORITY",flags,mode,p.returncode,p.stdout,p.stderr,flush=True)
            assert p.returncode!=0 and want in p.stdout+p.stderr
            assert not list(out.rglob("*.dll")) and not list(wd.rglob("entry.dll"))
print("DISCOVER_MIXED_AUTO_OR_MANUAL_NO_PE",flush=True)
