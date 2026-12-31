from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
held={"numeric":{7:["and_ ok int 4","and_ error AttributeError module 'operator' has no attribute 'and_'"],8:["or_ ok int 13","or_ error AttributeError module 'operator' has no attribute 'or_'"],9:["xor ok int 9","xor error AttributeError module 'operator' has no attribute 'xor'"],18:["iand ok int 4","iand error AttributeError module 'operator' has no attribute 'iand'"],19:["ior ok int 13","ior error AttributeError module 'operator' has no attribute 'ior'"],20:["ixor ok int 9","ixor error AttributeError module 'operator' has no attribute 'ixor'"],24:["pos ok int -3","pos error AttributeError module 'operator' has no attribute 'pos'"],37:["bool_and ok bool False","bool_and error AttributeError module 'operator' has no attribute 'and_'"],38:["bool_or ok bool True","bool_or error AttributeError module 'operator' has no attribute 'or_'"],39:["bool_xor ok bool False","bool_xor error AttributeError module 'operator' has no attribute 'xor'"]},"alias_binding":{7:["and_:alias ok bool True","and_:alias error AttributeError module 'operator' has no attribute 'and_'"],8:["or_:alias ok bool True","or_:alias error AttributeError module 'operator' has no attribute 'or_'"],9:["xor:alias ok bool True","xor:alias error AttributeError module 'operator' has no attribute 'xor'"],19:["iand:alias ok bool True","iand:alias error AttributeError module 'operator' has no attribute 'iand'"],20:["ior:alias ok bool True","ior:alias error AttributeError module 'operator' has no attribute 'ior'"],21:["ixor:alias ok bool True","ixor:alias error AttributeError module 'operator' has no attribute 'ixor'"],26:["pos:alias ok bool True","pos:alias error AttributeError module 'operator' has no attribute 'pos'"]},"callbacks":{9:["pos_return ok bool True","pos_return error AttributeError module 'operator' has no attribute 'pos'"],10:["pos_return:events ['pos']","pos_return:events []"]},"functional":{2:["reduce_or ok int 7","reduce_or error AttributeError module 'operator' has no attribute 'or_'"]}}
existing={"syntax":{37:["bool_and ok bool False","bool_and ok int 0"],38:["bool_or ok bool True","bool_or ok int 1"],39:["bool_xor ok bool False","bool_xor ok int 0"]},"callback_syntax":{9:["pos_return ok bool True","pos_return ok bool False"],10:["pos_return:events ['pos']","pos_return:events []"]}}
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
print("STRICT: 100 supported target rows exact CP312 each native, 20 explicit held target rows; direct syntax 42+22 raw exact and five unchanged old discrepancies; old12 exact; CP39 modzero split")
