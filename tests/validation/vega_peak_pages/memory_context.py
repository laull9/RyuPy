"""Read-only own job cgroup memory context for diagnostic page sampling."""
import json,sys
from screen import read_topology,chain
p=read_topology();out={}
for cg in chain(p['cgroup']):
    fields={}
    for n in ('memory.events','memory.max','memory.swap.max','memory.current','memory.swap.current'):
        f=cg/n
        if f.is_file():fields[n]=f.read_text().strip()
    out[str(cg)]=fields
print(json.dumps({'topology':p,'memory':out},sort_keys=True))
