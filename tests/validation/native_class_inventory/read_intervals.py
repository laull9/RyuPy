import pathlib,re,os,collections
root=pathlib.Path(os.environ["CLASS_RECEIPT"])
for pkg in ("tomli","texttable","docopt"):
    lines=(root/(pkg+"-linked-class-effects.txt")).read_text().splitlines()
    for si,s in enumerate(lines):
        if "Runtime(MakeClass)" not in s or "Array([]), Const(Null)" not in s: continue
        m=re.search(r"Assign \{ dest: (Idx::<LocalDecl>\(\d+\))",s);assert m
        local="Local("+m.group(1)+")"
        cls=re.search(r'Const\(Str\("([^"]+)"\)\)',s).group(1)
        tail=[]
        for t in lines[si:]:
            if t.startswith("FN ") or " TERM " in t:break
            tail.append(t)
            if "Runtime(FinalizeOrdinaryClass)" in t and local in t:break
        assert "Runtime(FinalizeOrdinaryClass)" in tail[-1] and local in tail[-1]
        cnt=collections.Counter()
        for t in tail:
            m=re.search(r"Runtime\(([^)]+)\)",t)
            kind=m.group(1) if m else t.split(": ",1)[-1].split(" {",1)[0]
            cnt[kind]+=1
        print("ACTUAL_EMPTY_BASE_INTERVAL",pkg,cls,len(tail),dict(cnt))
        for t in tail: print("INTERVAL",pkg,cls,t)
