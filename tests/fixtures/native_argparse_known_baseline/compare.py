from pathlib import Path
import sys
p=Path(sys.argv[1])
arms=("cp39","cp312","jit0","jit1","onefile")
def capture(label):
    status=(p/f"{label}.rc").read_text().strip()
    out=(p/f"{label}.out").read_text().splitlines()
    err=(p/f"{label}.err").read_bytes()
    assert status=="0",label
    return out,err
for group,n in (("ordinary",40),("errors",12),("controls",20),("control_errors",14),("argv",2),("held",8)):
    modes=arms if group!="held" else arms[:2]
    raw={arm:capture(group+"-"+arm) for arm in modes}
    assert all(len(x[0])==n for x in raw.values()),(group,{k:len(v[0]) for k,v in raw.items()})
    print("GROUP",group,"rows",n,"arms",len(modes))
    for arm in modes:
        a,b=raw["cp312"],raw[arm]
        diff=[(i,x,y) for i,(x,y) in enumerate(zip(a[0],b[0]),1) if x!=y]
        print("COMPARE",group,arm,"stdout_exact",n-len(diff),"different",len(diff),"stderr_exact",a[1]==b[1],"stderr_bytes",len(b[1]))
        for d in diff: print("DIFF",repr(d))
        if a[1]!=b[1]: print("STDERR_DIFF",repr(a[1]),repr(b[1]))
for group in ("error_exit","control_exit"):
    for arm in arms:
        label=group+"-"+arm
        print("PROCESS",label,"exit",(p/f"{label}.rc").read_text().strip(),"stdout",repr((p/f"{label}.out").read_bytes()),"stderr",repr((p/f"{label}.err").read_bytes()))
assert (p/"onefile-build.rc").read_text().strip()=="0"
