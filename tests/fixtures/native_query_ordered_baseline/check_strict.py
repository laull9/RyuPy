from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0", label
    assert not (p/f"{label}.err").read_bytes(), label
    return (p/f"{label}.out").read_text().splitlines()
diffs={
"edges":{
    2: ("empty:False:True ok []", "empty:False:True error ValueError bad query field: ''"),
    4: ("empty:True:True ok []", "empty:True:True error ValueError bad query field: ''"),
    25: ("zero_empty ok []","zero_empty error ValueError Max number of fields exceeded"),
    26: ("negative_empty ok []","negative_empty error ValueError Max number of fields exceeded"),
},
"callbacks":{
    6: ("bare_keep:events ['strict', 'keep']", "bare_keep:events ['strict', 'keep', 'keep']"),
    18: ("empty:events []","empty:events ['strict']"),
}}
counts={"order":11,"edges":43,"codec":19,"callbacks":18,"controls":15}
for group,n in counts.items():
    cp312=rows(group+"-cp312")
    cp39=rows(group+"-cp39")
    assert len(cp312)==len(cp39)==n,(group,len(cp312),len(cp39))
    mismatches={i:(a,b) for i,(a,b) in enumerate(zip(cp312,cp39),1) if a!=b}
    print("CP VERSION RAW",group,repr(mismatches))
    assert mismatches==diffs.get(group,{})
    for arm in ("jit0","jit1","onefile"):
        native=rows(group+"-"+arm)
        assert len(native)==n,(group,arm,len(native))
        mismatches=[(i,a,b) for i,(a,b) in enumerate(zip(cp312,native),1) if a!=b]
        print("NATIVE RAW",group,arm,"exact",n-len(mismatches),"different",len(mismatches),repr(mismatches))
        assert not mismatches,(group,arm,mismatches)
held39=rows("held-cp39")
held312=rows("held-cp312")
assert len(held39)==len(held312)==8
assert held39[0]=="bytes error UnicodeEncodeError 'ascii' codec can't encode character '\\ufffd' in position 0: ordinal not in range(128)"
assert held312[0]=="bytes ok [(b'a', b'1'), (b'b', b'\\xff')]"
assert held39[1:]==held312[1:]==["byte_sep ok [('a', '1'), ('b', '2')]","bytearray ok [(b'a', b'1')]","strict_invalid error UnicodeDecodeError 'utf-8' codec can't decode byte 0xff in position 0: invalid start byte","unknown_encoding error LookupError unknown encoding: unknown-xyz","subclass ok [('a', '1')]","compare 2","custom_max ok [('a', '1'), ('b', '2')]"]
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT: 91 target + 15 controls exact CP312 per native, six CP-version target rows, eight held CP-only raw each")
