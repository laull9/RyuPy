from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
counts={"numeric":72,"syntax":72,"callbacks":22,"callback_syntax":22,"alias_binding":28,"functional":4}
for group,n in counts.items():
    expected=rows(group+"-cp312")
    assert len(expected)==n and rows(group+"-cp39")==expected,group
    for arm in ("jit0","jit1","onefile"):
        native=rows(group+"-"+arm)
        assert len(native)==n,(group,arm,len(native))
        diff=[(i,a,b) for i,(a,b) in enumerate(zip(expected,native),1) if a!=b]
        print("NATIVE RAW",group,arm,"exact",n-len(diff),"different",len(diff),repr(diff))
        assert not diff,(group,arm,diff)
for arm in ("cp39","cp312"):
    assert rows("numeric-"+arm)==rows("syntax-"+arm)
    assert rows("callbacks-"+arm)==rows("callback_syntax-"+arm)
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT SEVEN: 126 target and 94 direct rows raw exact each native and dual CP")
