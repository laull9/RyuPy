"""Capture exact old host topology, without granting timing资格 or rerunning a rejected host."""
import json,sys,pathlib
from screen import snapshot,chain,check
P=pathlib.Path;core=int(sys.argv[1]);path=P(sys.argv[2]);tag=sys.argv[3]
try:
    s=snapshot(core)
    memory={}
    for cg in chain(s["cgroup"]):
        memory[str(cg)]={n:(cg/n).read_text().strip() for n in ("memory.events","memory.max","memory.swap.max") if (cg/n).is_file()}
    row={"tag":tag,"snapshot":s,"memory":memory}
except Exception as e:row={"tag":tag,"error":repr(e)}
with path.open("a") as f:f.write(json.dumps(row,sort_keys=True)+"\n")
rows=[json.loads(x) for x in path.read_text().splitlines()]
try:
    if len(rows)>=2:
        check([r["snapshot"] for r in rows],core)
        assert all(r["memory"]==rows[0]["memory"] for r in rows),"memory events/limits changed"
except Exception as e:
    print("BENCH_HOST_UNSCORED",tag,repr(e),flush=True)
    sys.exit(75)
