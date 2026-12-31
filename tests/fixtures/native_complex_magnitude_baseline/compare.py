"""Independent raw comparison and mathematical squared-midpoint diagnostic (CPython host only)."""
from pathlib import Path
from fractions import Fraction
from ast import literal_eval
import math
import struct
import sys
root=Path(sys.argv[1])
arms=("cp39","cp312","jit0","jit1","onefile")
maximum=sys.float_info.max
MAX=Fraction(maximum)
PREV=Fraction(math.nextafter(maximum,0.0))
THRESHOLD=MAX+(MAX-PREV)/2
def read(group,arm,count):
    stem=root/(group+"-"+arm)
    raw=tuple(stem.with_suffix(s).read_bytes() for s in (".out",".err",".rc"))
    assert raw[1:]==(b"",b"0\n"),(group,arm,raw[1:])
    lines=raw[0].decode().splitlines()
    assert len(lines)==count+1 and lines[-1]=="finished "+group,(group,arm,len(lines))
    return raw,lines[:-1]
def ratio(s):
    return Fraction(*literal_eval(s))
def even(v):
    return (struct.unpack(">Q",struct.pack(">d",v))[0]&1)==0
def exact_candidate(squared,v):
    if math.isinf(v):
        return squared>=THRESHOLD**2
    if v<0 or math.copysign(1.0,v)<0:
        return False
    r=Fraction(v)
    lower=(r+Fraction(math.nextafter(v,0.0)))/2 if v else Fraction(0)
    upper=THRESHOLD if v==maximum else (r+Fraction(math.nextafter(v,math.inf)))/2
    lo,hi=lower**2,upper**2
    return (squared>lo or (squared==lo and even(v))) and (squared<hi or (squared==hi and even(v)))
def classify(squared,row):
    tag,label,kind,display,extra=row.split("|")
    if kind=="error":
        assert display=="OverflowError" and extra=="absolute value too large",(tag,label,row)
        return "correct" if squared>=THRESHOLD**2 else "overflow-error-mismatch"
    assert kind=="float",(tag,label,row)
    value=float(display)
    if math.isfinite(value):
        assert Fraction(value)==ratio(extra),(tag,label,row)
    else:
        assert value==math.inf and extra=="special",(tag,label,row)
    if exact_candidate(squared,value): return "correct"
    if math.isfinite(value) and value>=0:
        if exact_candidate(squared,math.nextafter(value,math.inf)) or (value>0 and exact_candidate(squared,math.nextafter(value,0.0))):
            return "adjacent-1ulp"
    return "other"
def records(lines):
    result={}
    for line in lines:
        key=tuple(line.split("|",2)[:2])
        assert key not in result,key
        result[key]=line
    return result
data={}
for arm in arms:
    raw,lines=read("finite",arm,384)
    data[arm]=(raw,records(lines))
    assert len(data[arm][1])==384
for arm in arms:
    counts={"abs":{},"hypot":{}}
    input_diff=0
    diff={"abs":0,"hypot":0}
    for i in range(128):
        label=str(i)
        actual=data[arm][1]
        ref=data["cp312"][1]
        inp=actual[("input",label)]
        if inp!=ref[("input",label)]: input_diff+=1
        _,_,xs,ys,xr,yr=inp.split("|")
        x,y=ratio(xr),ratio(yr)
        assert Fraction(float(xs))==x and Fraction(float(ys))==y
        sq=x*x+y*y
        for kind in ("abs","hypot"):
            row=actual[(kind,label)]
            cl=classify(sq,row)
            counts[kind][cl]=counts[kind].get(cl,0)+1
            if row!=ref[(kind,label)]:
                diff[kind]+=1
                print("actual raw difference",arm,kind,label,ref[(kind,label)],"|",row)
    print("finite classification",arm,"input-differences",input_diff,"raw-vs-cp312",diff,"mathematical",counts)
    assert input_diff==0,(arm,input_diff)
for arm in arms:
    raw,lines=read("controls",arm,18)
    reference,r=read("controls","cp312",18)
    print("old controls",arm,"raw exact",raw==reference,"different",sum(a!=b for a,b in zip(lines,r)))
    for a,b in zip(r,lines):
        if a!=b: print("old control difference",arm,a,"|",b)
for arm in arms:
    raw,lines=read("held",arm,7)
    print("nonfinite constructor held",arm,"rows",len(lines))
    if arm in ("jit0","jit1","onefile"):
        assert all("|error|NotImplementedError|non-finite complex values are not supported" in line for line in lines),(arm,lines)
print("Test-only mathematical diagnostic, no raw mismatch normalized; no unittest product/replay or nonfinite scope change.")
