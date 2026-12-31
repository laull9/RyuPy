import pathlib
import sys
p=pathlib.Path(sys.argv[1])
def raw(label):
    return tuple((p/(label+s)).read_bytes() for s in (".out",".err",".rc"))
for group,count in (("prior",25),("finite",1800),("primitives",284),("controls",22)):
    cp=raw(group+"-cp312")
    other=raw(group+"-cp39")
    assert cp[1:]==other[1:]==(b"",b"0\n")
    a=cp[0].splitlines()
    b=other[0].splitlines()
    assert len(a)==len(b)==count+1,(group,len(a),len(b))
    assert a==b,(group,"CP version difference",[(x,y) for x,y in zip(a,b) if x!=y][:10])
    print("CP exact",group,count)
    for arm in ("jit0","jit1","onefile"):
        c=raw(group+"-"+arm)
        assert c[1:]==(b"",b"0\n"),(group,arm,c[1:])
        lines=c[0].splitlines()
        assert len(lines)==len(a),(group,arm,len(lines),len(a))
        diffs=[(x,y) for x,y in zip(a,lines) if x!=y]
        print("native",group,arm,"exact",count-len(diffs),"different",len(diffs))
        for x,y in diffs[:12]:
            print("difference",x.decode(),"|",y.decode())
for arm in ("cp39","cp312"):
    assert raw("held-"+arm)[1:]==(b"",b"0\n")
