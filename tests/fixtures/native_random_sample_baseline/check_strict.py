from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
expected_counts=[
    (13,"counts_empty_zero ok list [] True True","counts_empty_zero error IndexError pop from empty list True True"),
    (15,"counts_zero_zero ok list [] True True","counts_zero_zero error ValueError Total of counts must be greater than zero True True"),
    (17,"counts_zero_one error ValueError Sample larger than population or is negative True True","counts_zero_one error ValueError Total of counts must be greater than zero True True"),
    (23,"counts_negative_total error ValueError Counts must be non-negative True True","counts_negative_total error ValueError Total of counts must be greater than zero True True"),
]
total=0
for group,n in (("ordinary",48),("counts",28),("errors",12),("ownership",6),("controls",8)):
    raw={arm:rows(group+"-"+arm) for arm in ("cp39","cp312","jit0","jit1","onefile")}
    assert all(len(r)==n for r in raw.values()),(group,{k:len(v) for k,v in raw.items()})
    split=[(i,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw["cp39"]),1) if a!=b]
    assert split==(expected_counts if group=="counts" else []),(group,split)
    for arm in ("jit0","jit1","onefile"):
        assert raw[arm]==raw["cp312"],(group,arm,[(i,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw[arm]),1) if a!=b])
        print("STRICT",group,arm,n,"raw exact CP312")
    total+=n
assert total==102
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT_TOTAL",total,"CP39 literal count differences",len(expected_counts))
