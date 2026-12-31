from pathlib import Path
import sys
p=Path(sys.argv[1])
for version in ("cp39","cp312"):
    assert (p/f"held-{version}.rc").read_text().strip()=="0"
    assert not (p/f"held-{version}.err").read_bytes()
for group in ("order","edges","codec","callbacks","controls"):
    raw={}
    for arm in ("cp39","cp312","jit0","jit1","onefile"):
        assert (p/f"{group}-{arm}.rc").read_text().strip()=="0", (group,arm)
        assert not (p/f"{group}-{arm}.err").read_bytes(), (group,arm)
        raw[arm]=(p/f"{group}-{arm}.out").read_text().splitlines()
    assert len({len(x) for x in raw.values()})==1, (group,{k:len(v) for k,v in raw.items()})
    print("GROUP", group, "rows", len(raw["cp312"]))
    for arm in ("cp39","jit0","jit1","onefile"):
        mismatches=[(i+1,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw[arm])) if a!=b]
        print("COMPARE", group, arm, "exact", len(raw[arm])-len(mismatches), "different", len(mismatches))
        for row in mismatches:
            print("DIFF",repr(row))
    if group!="controls":
        for arm in ("jit0","jit1","onefile"):
            errors=[x for x in raw[arm] if " error AttributeError " in x]
            assert len(errors)==sum(not ":events " in x for x in raw["cp312"]), (group,arm,errors)
    else:
        print("CONTROL RAW differences remain diagnostic, not waived")
assert (p/"onefile-build.rc").read_text().strip()=="0"
