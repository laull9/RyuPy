"""Strict ordinary JSONDecoder gate; literal CP version diagnostics from formal510b."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
VERSIONS={
  "error decode-int-type TypeError expected string or bytes-like object, got 'int' same False": "error decode-int-type TypeError expected string or bytes-like object same False",
  "error index-float TypeError 'float' object cannot be interpreted as an integer same False": "error index-float TypeError integer argument expected, got float same False",
  "error ctor-positional TypeError JSONDecoder.__init__() takes 1 positional argument but 2 were given same False": "error ctor-positional TypeError __init__() takes 1 positional argument but 2 were given same False",
  "error ctor-unknown TypeError JSONDecoder.__init__() got an unexpected keyword argument 'unknown' same False": "error ctor-unknown TypeError __init__() got an unexpected keyword argument 'unknown' same False"
}
HELD=["custom-index (2, 3) ['index']","str-subclass ([1], 3)","custom-cls 42 ['index', 'decode-override']","scanner-internals Scanner (42, 2)","saved-bound True True","class-descriptor (1, 1)","finished held"]
def raw(group,arm):
    stem=root/(group+"-"+arm)
    out,err,rc=tuple(stem.with_suffix(s).read_bytes() for s in (".out",".err",".rc"))
    assert err==b"" and rc==b"0\n",(group,arm,err,rc)
    return out
seen=set()
for group,count in (("raw",34),("decode",23),("indices",23),("hooks",12),("reentrant",2),("metadata",4),("controls",18)):
    cp=raw(group,"cp312")
    lines=cp.decode().splitlines()
    assert len(lines)==count+1 and lines[-1]=="finished "+group
    assert cp==("\n".join(lines)+"\n").encode()
    expected=[]
    for line in lines:
        if line in VERSIONS: seen.add(line)
        expected.append(VERSIONS.get(line,line))
    assert raw(group,"cp39")==("\n".join(expected)+"\n").encode(),(group,"CP version raw mismatch")
    for arm in ("jit0","jit1","onefile"):
        actual=raw(group,arm)
        if actual!=cp:
            a=actual.decode().splitlines()
            print("strict unexpected raw difference",group,arm,"row counts",len(lines),len(a))
            for x,y in zip(lines,a):
                if x!=y: print("strict difference",repr(x),"|",repr(y))
            raise AssertionError((group,arm,"raw mismatch"))
        print("strict raw exact CP312",group,arm,count)
assert seen==set(VERSIONS)
print("strict existing CP version wording rows",len(seen),"native matches CP312 exact")
for arm in ("cp39","cp312"):
    assert raw("held",arm)==("\n".join(HELD)+"\n").encode(),(arm,"held raw mismatch")
print("CP-only held extension rows",len(HELD)-1)
