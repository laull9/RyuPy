"""Raw diagnostic only (CP versions and unsupported constructor are not normalized)."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
arms=("cp39","cp312","jit0","jit1","onefile")
def raw(group,arm):
    stem=root/(group+"-"+arm)
    return tuple(stem.with_suffix(s).read_bytes() for s in (".out",".err",".rc"))
def read(group,arm):
    out,err,rc=raw(group,arm)
    assert err==b"" and rc==b"0\n",(group,arm,err,rc)
    lines=out.decode().splitlines()
    assert lines[-1]=="finished "+group
    result={}
    for line in lines[:-1]:
        cat,label,*rest=line.split(" ",2)
        key=(cat if cat in ("events","detail","meta") else "result",label)
        assert key not in result,(group,arm,line)
        result[key]=line
    return result
for group in ("raw","decode","indices","hooks","reentrant","metadata","controls"):
    cp=read(group,"cp312")
    old=read(group,"cp39")
    for arm in arms:
        now=read(group,arm)
        shared=set(cp)&set(now)
        diff=[k for k in shared if cp[k]!=now[k]]
        absent=sorted(set(cp)-set(now))
        added=sorted(set(now)-set(cp))
        print("comparison",group,arm,"raw exact",raw(group,arm)==raw(group,"cp312"),
              "rows",len(now),"shared exact",len(shared)-len(diff),"shared different",len(diff),"absent",len(absent),"added",len(added))
        for k in sorted(diff):
            print("actual difference",group,arm,k,cp[k],"|",now[k])
        for k in absent: print("actual absent row",group,arm,k,cp[k])
        for k in added: print("actual added row",group,arm,k,now[k])
        if group!="controls" and arm not in ("cp39","cp312"):
            print("actual JSONDecoder absent",group,arm,sum("AttributeError" in v and "JSONDecoder" in v for v in now.values()))
for arm in ("cp39","cp312"):
    out,err,rc=raw("held",arm)
    assert err==b"" and rc==b"0\n" and out.endswith(b"finished held\n")
print("Held CP-only custom index/str subclass/cls/scanner/bound descriptor; no native product or buffer/iterator path.")
