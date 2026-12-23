"""从实际 ILC 输入还原委托图。只有启动登记的顶层及其创建的嵌套函数能读取 exec 常量。"""
import copy
import json
import sys
from pathlib import Path

RT = "[RyuPy.Runtime]RyuPy.Runtime."
UNIT = RT+"PyModuleExecute::.ctor[32;0;2](Object,IntPtr)->Void"
DEF = RT+"PyOwnedCall::.ctor[32;0;2](Object,IntPtr)->Void"
REGISTER = RT+"PyExecUnits::Register[0;0;2](String,"+RT+"PyModuleExecute)->Void"
CONSTANT = RT+"PyExecUnits::OwnedConstant[0;0;2](Object,Object)->Object"


def verify(pe, manifest):
    methods = {m["Name"]:m["IL"] for m in pe["Methods"]}
    bindings, registered, readers = {}, {}, set()
    for routine, ops in methods.items():
        for pos,i in enumerate(ops):
            op,arg=i["Op"],i["Arg"]
            assert not (op=="ldstr" and arg=="@exec-owned-const")
            if op=="call" and arg==CONSTANT:
                readers.add(routine)
            elif op=="call" and arg==REGISTER:
                block=ops[pos-4:pos]
                assert [u["Op"] for u in block]==["ldstr","ldnull","ldftn","newobj"] and block[3]["Arg"]==UNIT
                target=block[2]["Arg"]
                assert target in methods and target not in registered
                registered[target]=int(block[0]["Arg"])
            elif op=="newobj" and arg==DEF:
                assert ops[pos-2]["Op"]=="ldnull" and ops[pos-1]["Op"]=="ldftn" and ops[pos+1]["Op"]=="stsfld"
                field,thunk=ops[pos+1]["Arg"],ops[pos-1]["Arg"]
                assert field not in bindings and thunk in methods
                bindings[field]={u["Arg"] for u in methods[thunk] if u["Op"]=="call" and u["Arg"] in methods}
                assert bindings[field]
    inferred=set(registered)
    todo=list(inferred)
    while todo:
        body=todo.pop()
        for i in methods[body]:
            if i["Op"]=="ldsfld" and i["Arg"] in bindings:
                for inner in bindings[i["Arg"]]-inferred:
                    inferred.add(inner)
                    todo.append(inner)
    assert readers & registered.keys() and readers - registered.keys()
    assert readers <= inferred,readers - inferred
    units=manifest["compiled_exec_units"]["units"]
    assert len(registered)==len(units) and len(units)>=7
    for u in units:
        desc=u["init"]
        names=[m for m in methods if m.startswith(desc["owner"]+"::")]
        assert registered[names[u["init_slot"]]]==u["id"]
        assert names[u["init_slot"]].startswith(desc["owner"]+"::"+desc["name"]+"[")
    return len(registered),len(inferred),len(readers)


if __name__=="__main__":
    pe=json.loads(Path(sys.argv[1]).read_bytes())
    manifest=json.loads(next(Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
    counts=verify(pe,manifest)
    main=manifest["modules"][0]["init"]
    mutant=copy.deepcopy(pe)
    caller=next(m for m in mutant["Methods"] if m["Name"].startswith(main["owner"]+"::"+main["name"]+"["))
    caller["IL"].append({"Op":"call","Arg":CONSTANT})
    try:verify(mutant,manifest)
    except AssertionError:pass
    else:raise AssertionError("普通模块入口冒用 exec 常量 ABI 未被拒绝")
    print("EXEC_CONSTANT_NATIVE_OWNERSHIP",*counts)
