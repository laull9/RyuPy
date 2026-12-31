"""Supplemental raw TestCase format diagnostic; original frozen comparator independent."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def raw(group,arm):
    stem=root/("format-"+group+"-"+arm)
    return tuple(stem.with_suffix(s).read_bytes() for s in (".out",".err",".rc"))
for group,count in (("direct",55),("assertion-format",73)):
    cp=raw(group,"cp312")
    other=raw(group,"cp39")
    assert cp[1:]==other[1:]==(b"",b"0\n")
    a=cp[0].splitlines()
    b=other[0].splitlines()
    assert len(a)==len(b)==count+1,(group,len(a),len(b))
    assert a==b,(group,[(x,y) for x,y in zip(a,b) if x!=y])
    print("format CP exact",group,count)
    for arm in ("jit0","jit1","onefile"):
        c=raw(group,arm)
        assert c[1:]==(b"",b"0\n"),(group,arm,c[1:])
        lines=c[0].splitlines()
        assert len(lines)==len(a),(group,arm,len(lines),len(a))
        diffs=[(x,y) for x,y in zip(a,lines) if x!=y]
        print("format native",group,arm,"exact",count-len(diffs),"different",len(diffs))
        for x,y in diffs:
            print("format difference",x.decode(),"|",y.decode())
