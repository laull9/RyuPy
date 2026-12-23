"""在实际 ILC 输入中检查真实模块注册/init、自引用的委托及所有隐式调用，不信单边清单。"""
import json,pathlib,sys
pe=json.loads(pathlib.Path(sys.argv[1]).read_bytes())
m=json.loads(next(pathlib.Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
methods={x["Name"]:x["IL"] for x in pe["Methods"]}
dependent={name:[i for i,x in enumerate(ops) if x["Op"]=="call" and "PyExecUnits::ModuleTop[" in str(x["Arg"])] for name,ops in methods.items()}
[(issuer,where)]=[(n,indexes) for n,indexes in dependent.items() if indexes]
assert len(where)==5,(issuer,where)
origins=[]
for name,ops in methods.items():
    for i,x in enumerate(ops):
        if x["Op"]=="call" and "PyModules::RegisterInstanceSourceLocated[" in str(x["Arg"]):
            assert ops[i-2]["Op"]=="ldftn" and ops[i-1]["Op"]=="newobj"
            origins.append(ops[i-2]["Arg"])
assert origins.count(issuer)==1,(origins,issuer)
for i in where:
    # 类型签名/调用方不可用模块名称或声明顺序冒充。每个调用都重新从隐藏形参取实际实例。
    leading=methods[issuer][i-8:i]
    assert len(leading)==8 and leading[0]["Op"].startswith("ldarg") and leading[1]["Op"]=="ldnull" and leading[2]["Op"]=="ldftn" and leading[2]["Arg"]==issuer, leading
    assert leading[3]["Op"]=="newobj" and "PyModuleExecute::.ctor" in leading[3]["Arg"] and leading[4]["Arg"]=="@exec-module-unit",leading
units=m["compiled_exec_units"]["units"]
import hashlib
frozen=[("initial=key\ndef capture():\n    return key\ndef record():\n    return 'module stamp!'"),"def check():\n    if ledger.fail:\n        raise ValueError('one failed import')\nverified = check()","should_not_run = 99","after = key + 3","last = after + 1"]
assert {v["source_sha256"] for v in units}=={hashlib.sha256(t.encode()).hexdigest() for t in frozen}
print("ACTUAL_MODULE_TOP_PE",len(where),len(units),issuer)
