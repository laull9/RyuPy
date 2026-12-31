from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
counts={"numeric":45,"syntax":45,"alias_binding":45,"callbacks":24,"callback_syntax":24,"functional":6,"controls":12}
for group,n in counts.items():
    raw={arm:rows(group+"-"+arm) for arm in ("cp39","cp312","jit0","jit1","onefile")}
    assert all(len(x)==n for x in raw.values()),(group,{k:len(v) for k,v in raw.items()})
    print("GROUP",group,"rows",n)
    for arm in ("cp39","jit0","jit1","onefile"):
        diff=[(i,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw[arm]),1) if a!=b]
        print("COMPARE",group,arm,"exact",n-len(diff),"different",len(diff))
        for d in diff: print("DIFF",repr(d))
        if arm!="cp39" and group in ("numeric","alias_binding","callbacks","functional"):
            errors=[x for x in raw[arm] if " error AttributeError " in x]
            assert len(errors)==(12 if group=="callbacks" else n),(group,arm,errors)
for arm in ("cp39","cp312"):
    for a,b in (("numeric","syntax"),("callbacks","callback_syntax")):
        first,second=rows(a+"-"+arm),rows(b+"-"+arm)
        diff=[(i,x,y) for i,(x,y) in enumerate(zip(first,second),1) if x!=y]
        print("DIRECT SYNTAX ORACLE",arm,a,b,repr(diff))
assert (p/"onefile-build.rc").read_text().strip()=="0"
