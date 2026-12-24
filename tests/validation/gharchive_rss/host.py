"""Separate low-shell RSS host snapshots; reuse exact prior topology/noise checks."""
import json,pathlib,sys
from screen import snapshot,check,chain
core=int(sys.argv[1]);tag=sys.argv[2];path=pathlib.Path(sys.argv[3])
p=snapshot(core)
memory={}
for cg in chain(p['cgroup']):
    fields={}
    for name in ('memory.events','memory.max','memory.swap.max','memory.current','memory.swap.current'):
        file=cg/name
        if file.is_file():fields[name]=file.read_text().strip()
    memory[str(cg)]=fields
with path.open('a',encoding='utf-8') as f:f.write(json.dumps({'tag':tag,'snapshot':p,'memory':memory})+'\n')
rows=[json.loads(x) for x in path.read_text().splitlines()]
if len(rows)>=2:
    check([r['snapshot'] for r in rows],core)
    def memkey(row):
        return {k:{n:v for n,v in fields.items() if n in ('memory.events','memory.max','memory.swap.max')} for k,fields in row['memory'].items()}
    assert all(memkey(r)==memkey(rows[0]) for r in rows[1:]),'memory events or limits changed'
print('RSS_HOST_SNAPSHOT',tag,flush=True)
