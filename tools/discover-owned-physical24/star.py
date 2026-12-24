"""Explicit discovery must not borrow a real ordinary star edge."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
here=Path(__file__).resolve().parent
fixture=here.parents[1]/"tests/fixtures/native_discovered_owner_flow"
cli=sys.argv[1]
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
for case in ("factory_with_star","old_alias"):
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td)
        if case=="factory_with_star":
            names=("origin.py","relay.py","ledger.py","typed.py")
            for name in names:(wd/name).write_bytes((fixture/name).read_bytes())
            (wd/"star_leaf.py").write_text("payload=13\n")
            names=names+("star_leaf.py",)
            source=(fixture/"success.py").read_text()+"\nfrom star_leaf import *\nprint('star',payload)\n"
        else:
            old=here.parents[1]/"tests/cases/flow_alias/ordinary_flow_alias"
            names=("initial.py","origin.py")
            for name in names:(wd/name).write_bytes((old/name).read_bytes())
            source=(old/"entry.py").read_text()
        entry=wd/"entry.py";entry.write_text(source)
        resource=wd/"resources.json"
        resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":Path(name).stem,"files":[]} for name in names]}))
        for mode in ("JIT","AOT"):
            out=wd/"out"
            flags=["--discover-owned-closures"]
            cmd=[cli,"--native","run",entry,*flags] if mode=="JIT" else [cli,"--native","build",entry,"--onefile","-o",out,*flags,"--resources",resource]
            p=subprocess.run(cmd,cwd=wd,env=env,capture_output=True,timeout=240)
            print("V24_DISCOVERY_STAR_GRAPH_CLOSED",case,mode,p.returncode,p.stdout,p.stderr,flush=True)
            assert p.returncode!=0 and b"E0100" in p.stdout+p.stderr
            assert not list(out.rglob("*.dll")) and not list(wd.rglob("entry.dll"))
print("V24_BOTH_STAR_GRAPHS_EXPLICITLY_REJECTED_NO_PE",flush=True)
