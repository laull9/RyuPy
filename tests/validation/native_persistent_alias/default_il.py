"""默认原生产物的字典写热路和模块执行 IL 必须与原始产品一致。"""
import json,pathlib,sys
def read(p):
    data=json.loads(pathlib.Path(p).read_bytes())
    selected={}
    for m in data["Methods"]:
        name=m["Name"]
        if any(s in name for s in (".PyDict::Set[",".PyDict::DeleteIfPresent[",".PyDict::Clear[",".PyDict::PopLastScalar[",".StringPairAccess::TrySet[",".StringPairAccess::TryIncrementDiscardedKey[",".StringPairAccess::TryIncrementMaterializedKey[",".PyModuleInstances::Execute[")):
            selected[name]=[(i["Offset"],i["Op"],i["Arg"],i["Pop"],i["Push"],i["CallArgs"],i["CallReturns"]) for i in m["IL"]]
    return selected
a,b=map(read,sys.argv[1:3])
assert len(a)>=10 and a.keys()==b.keys(),(list(a),list(b))
for name in a:assert a[name]==b[name],name
print("DEFAULT_ALIAS_OBSERVER_IL_UNCHANGED",len(a))
