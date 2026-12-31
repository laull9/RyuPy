"""Strict ordinary unittest scope; only predeclared existing binder wording differs."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def raw(group,arm):
    stem=root/(group+"-"+arm)
    return tuple(stem.with_suffix(s).read_bytes() for s in (".out",".err",".rc"))
def binder_rows():
    result={}
    for name in ("assertAlmostEqual","assertNotAlmostEqual"):
        for tag, cp, native in (
            ("zero-args","missing 2 required positional arguments: 'first' and 'second'","missing 2 required positional arguments: 'first' and 'second'"),
            ("one-arg","missing 1 required positional argument: 'second'","missing 1 required positional argument: 'second'"),
            ("extra","takes from 3 to 6 positional arguments but 7 were given","takes 6 positional arguments but 7 were given"),
            ("unknown-keyword","got an unexpected keyword argument 'unknown'","got an unexpected keyword argument 'unknown'"),
        ):
            label=name+"-"+tag
            prefix="error "+label+" TypeError "
            ending=" same False"
            result[label]=(prefix+name+"() "+cp+ending,prefix+"TestCase."+name+"() "+cp+ending,prefix+name+"() "+native+ending)
    return result
expected=binder_rows()
for group,count in (("assertions",94),("callbacks",52),("round",25),("controls",13),("format-direct",55),("format-assertion-format",73)):
    cp39=raw(group,"cp39")
    cp312=raw(group,"cp312")
    assert cp39[1:]==cp312[1:]==(b"",b"0\n"),group
    a=cp39[0].decode().splitlines()
    b=cp312[0].decode().splitlines()
    assert len(a)==len(b)==count+1,(group,len(a),len(b))
    seen=set()
    for x,y in zip(a,b):
        label=y.split(" ",2)[1]
        if group=="assertions" and label in expected:
            first,second,_=expected[label]
            assert (x,y)==(first,second),(group,label,x,y)
            seen.add(label)
        else:
            assert x==y,(group,x,y)
    assert len(seen)==(8 if group=="assertions" else 0)
    if group=="assertions":
        assert cp39[0]==("\n".join(a)+"\n").encode()
        assert cp312[0]==("\n".join(b)+"\n").encode()
    else:
        assert cp39==cp312,(group,"CP raw mismatch")
    for arm in ("jit0","jit1","onefile"):
        c=raw(group,arm)
        assert c[1:]==(b"",b"0\n"),(group,arm,c[1:])
        if group!="assertions":
            assert c==cp312,(group,arm,"raw mismatch")
            print("strict raw exact",group,arm,count)
            continue
        lines=c[0].decode().splitlines()
        assert len(lines)==len(b),(group,arm,len(lines))
        seen=set()
        for y,z in zip(b,lines):
            label=y.split(" ",2)[1]
            if label in expected:
                assert z==expected[label][2],(group,arm,label,z,expected[label][2])
                seen.add(label)
            else:
                assert z==y,(group,arm,y,z)
        assert len(seen)==8
        expected_bytes=("\n".join(expected[y.split(" ",2)[1]][2] if y.split(" ",2)[1] in expected else y for y in b)+"\n").encode()
        assert c[0]==expected_bytes,(group,arm,"raw mismatch")
        print("strict raw exact assertions",arm,86,"predeclared unchanged binder diagnostics",len(seen))
