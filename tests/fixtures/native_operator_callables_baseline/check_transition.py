from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
held={}
existing={}
version={"numeric":{44:["modzero error ZeroDivisionError integer modulo by zero","modzero error ZeroDivisionError integer division or modulo by zero"]},"syntax":{44:["modzero error ZeroDivisionError integer modulo by zero","modzero error ZeroDivisionError integer division or modulo by zero"]}}
counts={"numeric":45,"syntax":45,"alias_binding":45,"callbacks":24,"callback_syntax":24,"functional":6,"controls":12}
for group,n in counts.items():
    cp312=rows(group+"-cp312")
    cp39=rows(group+"-cp39")
    assert len(cp312)==len(cp39)==n,(group,len(cp312),len(cp39))
    changes={i:[a,b] for i,(a,b) in enumerate(zip(cp312,cp39),1) if a!=b}
    print("CP VERSION RAW",group,repr(changes))
    assert changes==version.get(group,{})
    for arm in ("jit0","jit1","onefile"):
        native=rows(group+"-"+arm)
        assert len(native)==n,(group,arm,len(native))
        changes={i:[a,b] for i,(a,b) in enumerate(zip(cp312,native),1) if a!=b}
        print("NATIVE RAW",group,arm,"exact",n-len(changes),"different",len(changes),repr(changes))
        assert changes==held.get(group,existing.get(group,{})),(group,arm,changes)
for arm in ("cp39","cp312"):
    assert rows("numeric-"+arm)==rows("syntax-"+arm)
    assert rows("callbacks-"+arm)==rows("callback_syntax-"+arm)
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT: all 120 original target rows exact CP312 each native (including 20 newly supported); direct syntax 45+24 raw exact; old12 exact; CP39 modzero split")
