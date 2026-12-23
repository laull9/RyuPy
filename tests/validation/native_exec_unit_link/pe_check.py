"""独立核对磁盘 PE 真实启动 IL、方法槽和名称归属；输入来自仓库现有纯读取 PE 审计器。"""
import copy
import json
import sys
from pathlib import Path

RT = "[RyuPy.Runtime]RyuPy.Runtime."
REGISTER = RT + "PyExecUnits::Register[0;0;2](String," + RT + "PyModuleExecute)->Void"
CTOR = RT + "PyModuleExecute::.ctor[32;0;2](Object,IntPtr)->Void"
LOAD = RT + "PyExecUnits::LoadTop[0;0;2](Object,String)->Object"
STORE = RT + "PyExecUnits::StoreTop[0;0;3](Object,String,Object)->Void"
NORMAL = RT + "PyModuleInstances::LoadName[0;0;2](Object,String)->Object"


def name(desc):
    return desc["owner"] + "::" + desc["name"] + "["


def verify(doc, pe):
    refs = [r for r in doc["emitted_delegate_references"] if r["role"] == "compiled_exec_init"]
    units = doc["compiled_exec_units"]["units"]
    assert len(units) == len(refs) == 2
    methods = pe["Methods"]
    def exact(desc):
        found = [m for m in methods if m["Name"].startswith(name(desc))]
        assert len(found) == 1, desc
        return found[0]
    tops = {}
    for unit in units:
        targets = [r for r in refs if r["function_id"] == unit["function_id"]]
        assert len(targets) == 1
        r = targets[0]
        assert r["target"] == unit["init"]
        target, source = exact(unit["init"]), exact(r["site"]["source_method"])
        owner = unit["init"]["owner"] + "::"
        ordered = [m for m in methods if m["Name"].startswith(owner)]
        assert ordered[unit["init_slot"]] is target
        pos = r["site"]["instruction"]
        assert pos >= 2
        group = source["IL"][pos-2:pos+3]
        assert [(i["Op"],i["Arg"]) for i in group] == [
            ("ldstr", str(unit["id"])),("ldnull",None),("ldftn",target["Name"]),
            ("newobj",CTOR),("call",REGISTER)], group
        assert target["Name"] not in tops
        tops[target["Name"]] = target
    seen = {k:0 for k in (LOAD,STORE,NORMAL,REGISTER)}
    for m in methods:
        for i in m["IL"]:
            item = i["Arg"]
            if i["Op"] not in ("call","callvirt") or item not in seen:
                continue
            seen[item] += 1
            if item in (LOAD,STORE): assert m["Name"] in tops
            if item == NORMAL: assert m["Name"] not in tops
    assert seen[REGISTER] == len(units) and all(seen.values()), seen
    return seen


if __name__ == "__main__":
    doc, pe = (json.loads(Path(p).read_bytes()) for p in sys.argv[1:3])
    ok = verify(doc,pe)
    for field in ("id","init_slot","function_id"):
        mutant = copy.deepcopy(doc)
        units = mutant["compiled_exec_units"]["units"]
        units[0][field], units[1][field] = units[1][field], units[0][field]
        try:
            verify(mutant,pe)
        except AssertionError:
            continue
        raise AssertionError("错误身份未被拒绝: "+field)
    print("EXEC_UNIT_REAL_PE_OK", *ok.values())
