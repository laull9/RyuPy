from pathlib import Path
import sys
root=Path(sys.argv[1])
def raw(label):
    stem=root/label
    return tuple(stem.with_suffix(s).read_bytes() for s in (".out",".err",".rc"))
for case in ("numeric","named","search","deferred","dates","timezone","controls"):
    a=raw(case+"-cp39")
    b=raw(case+"-cp312")
    assert a[1:]==b[1:]==(b"",b"0\n"),(case,a[1:],b[1:])
    assert a[0].endswith(("finished parse-"+case+"\n").encode()) and b[0].endswith(("finished parse-"+case+"\n").encode())
    print("CP comparison",case,"raw exact",a==b,"rows",len(b[0].splitlines())-1)
    if a!=b:
        print("CP version-specific raw outputs above")
    for arm in ("jit0","jit1","onefile"):
        if not (root/(case+"-"+arm+".rc")).exists():
            print("native unavailable",case,arm,"actual OneFile build failure above")
            continue
        c=raw(case+"-"+arm)
        print("native comparison",case,arm,"exit",c[2].decode().strip(),"stdout-bytes",len(c[0]),"stderr-bytes",len(c[1]),"raw exact CP312",b==c)
print("Original public diagnostic only; no native whole-suite, relocation, fixed20 or business fallback claim.")
