from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
counts={"typed":76,"dynamic":76,"operators":152,"augmented":76,"paired":38,"mixed":84,"controls":18}
for group,n in counts.items():
    raw={arm:rows(group+"-"+arm) for arm in ("cp39","cp312","jit0","jit1","onefile")}
    assert all(len(x)==n for x in raw.values()),(group,{k:len(v) for k,v in raw.items()})
    print("GROUP",group,"rows",n)
    for arm in ("cp39","jit0","jit1","onefile"):
        diff=[(i,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw[arm]),1) if a!=b]
        print("COMPARE",group,arm,"exact",n-len(diff),"different",len(diff))
        for d in diff: print("DIFF",repr(d))
    if group in ("typed","dynamic","augmented","operators"):
        assert raw["cp39"]==raw["cp312"],group
assert (p/"onefile-build.rc").read_text().strip()=="0"
