from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
held={7:("float_compensation_held ok float 1.0","float_compensation_held ok float 0.0")}
for group,n in (("direct",82),("alias",82),("controls",16)):
    cp312=rows(group+"-cp312")
    wanted=held if group=="controls" else {}
    assert len(cp312)==n
    for arm in ("cp39","jit0","jit1","onefile"):
        native=rows(group+"-"+arm)
        assert len(native)==n,(group,arm,len(native))
        diff={i:(a,b) for i,(a,b) in enumerate(zip(cp312,native),1) if a!=b}
        print("RAW",group,arm,"exact",n-len(diff),"different",len(diff),repr(diff))
        assert diff==wanted,(group,arm,diff)
for arm in ("cp39","cp312","jit0","jit1","onefile"):
    assert rows("direct-"+arm)==rows("alias-"+arm)
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT SUM: direct82 + alias82 raw exact both CP and all native; controls15 exact and literal held CP3121.0 CP39/native0.0")
