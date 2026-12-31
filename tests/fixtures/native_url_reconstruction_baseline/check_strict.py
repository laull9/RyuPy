from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
diffs={"split":{7:["http_relative ok 'http:path'","http_relative ok 'http:///path'"],21:["file_relative ok 'file:relative'","file_relative ok 'file:///relative'"],24:["mms_relative ok 'mms:relative'","mms_relative ok 'mms:///relative'"],25:["rtsps_empty ok 'rtsps://'","rtsps_empty ok 'rtsps:'"],26:["rtsps_absolute ok 'rtsps:///p'","rtsps_absolute ok 'rtsps:/p'"],27:["itms_empty ok 'itms-services://'","itms_empty ok 'itms-services:'"],28:["itms_absolute ok 'itms-services:///p'","itms_absolute ok 'itms-services:/p'"]},"parse":{6:["params_empty ok 'http:a'","params_empty ok 'http:///a'"],7:["params_http_relative ok 'http:a;p'","params_http_relative ok 'http:///a;p'"],14:["params_mms ok 'mms:;p'","params_mms ok 'mms:///;p'"],15:["params_itms ok 'itms-services://'","params_itms ok 'itms-services:'"]}}
counts={"split":37,"parse":16,"shape":24,"identity":9,"controls":10}
for group,n in counts.items():
    cp312=rows(group+"-cp312")
    cp39=rows(group+"-cp39")
    assert len(cp312)==len(cp39)==n,(group,len(cp312),len(cp39))
    changes={i:[a,b] for i,(a,b) in enumerate(zip(cp312,cp39),1) if a!=b}
    print("CP VERSION RAW",group,repr(changes))
    assert changes==diffs.get(group,{})
    for arm in ("jit0","jit1","onefile"):
        native=rows(group+"-"+arm)
        assert len(native)==n,(group,arm,len(native))
        changes=[(i,a,b) for i,(a,b) in enumerate(zip(cp312,native),1) if a!=b]
        print("NATIVE RAW",group,arm,"exact",n-len(changes),"different",len(changes),repr(changes))
        assert not changes,(group,arm,changes)
assert rows("held-cp39")==rows("held-cp312")==["bytes ok b'http://host/a?x=1#f'","mixed error TypeError Cannot mix str and non-str arguments","mixed_empty ok 'http:///a'","surrogate ok '\\ud800'","subclass ok 'path'","iter","custom_iter ok 'http://host/a'","mutable_scheme ok 'x-test:///a'"]
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT: 86 target + 10 old controls exact CP312 each native; 11 literal CP-version rows and 8 held CP-only")
