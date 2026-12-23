"""核对实际 ILC 输入中的具名委托注册顺序、文件名与代码源摘要，不相信报告单边证据。"""
import ast
import copy
import hashlib
import json
import pathlib
import sys

RT = "[RyuPy.Runtime]RyuPy.Runtime."
CTOR = RT+"PyModuleExecute::.ctor[32;0;2](Object,IntPtr)->Void"
REG = RT+"PyExecUnits::Register[0;0;2](String,"+RT+"PyModuleExecute)->Void"
NAMED = RT+"PyExecUnits::RegisterNamed[0;0;3](String,String,"+RT+"PyModuleExecute)->Void"
ADMIT = RT+"PyCompiledExecObject::AdmitCompiledSites[0;0;0]()->Void"


def expected(source):
    result = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node,ast.Call) or len(node.args)!=3:continue
        a,b,c=node.args
        if not (isinstance(b,ast.Constant) and isinstance(b.value,str) and isinstance(c,ast.Constant) and c.value=="exec"):
            continue
        # 由原始夹具独立枚举条件的全部叶，不执行条件、不从编译器报告补预期。
        pending=[a]; texts=[]
        while pending:
            arg=pending.pop()
            if isinstance(arg,ast.IfExp): pending.extend([arg.body,arg.orelse])
            elif isinstance(arg,ast.Constant) and isinstance(arg.value,str):texts.append(arg.value)
            else:break
        else:
            for text in texts:
                try: ast.parse(text)
                except SyntaxError:continue
                result.add((hashlib.sha256(text.encode()).hexdigest(),b.value))
    return result


def verify(pe, manifest, desired, admission=ADMIT):
    table=manifest["compiled_exec_units"]
    files={f["id"]:f["filename"] for f in table["source_filenames"]}
    units={u["id"]:u for u in table["units"]}
    assert len(files)==len(units) and set(files)==set(units)
    assert {(u["source_sha256"],files[n]) for n,u in units.items() if files[n]!="<string>"}==desired
    methods={m["Name"]:m["IL"] for m in pe["Methods"]}
    visited=set();admit=0
    for ops in methods.values():
        for i,x in enumerate(ops):
            if x["Op"]!="call":continue
            arg=x["Arg"]
            if arg==admission:admit+=1
            if arg not in (REG,NAMED):continue
            named=arg==NAMED
            group=ops[i-(5 if named else 4):i]
            assert [s["Op"] for s in group]==(["ldstr","ldstr"] if named else ["ldstr"])+["ldnull","ldftn","newobj"]
            identity=int(group[0]["Arg"]); filename=group[1]["Arg"] if named else "<string>"
            assert identity not in visited and files[identity]==filename and group[-1]["Arg"]==CTOR
            u=units[identity]; desc=u["init"]; ordered=[m for m in methods if m.startswith(desc["owner"]+"::")]
            assert ordered[u["init_slot"]]==group[-2]["Arg"] and group[-2]["Arg"].startswith(desc["owner"]+"::"+desc["name"]+"[")
            visited.add(identity)
    assert visited==set(units) and admit==1
    return len(units),len(desired),admit


if __name__=="__main__":
    pe=json.loads(pathlib.Path(sys.argv[1]).read_bytes())
    manifest=json.loads(next(pathlib.Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
    wanted=expected(pathlib.Path(sys.argv[3]).read_text())
    counts=verify(pe,manifest,wanted)
    # 两个源完全相同但 filename 不同的单元，调换展示标签不能蒙混过关。
    mutant=copy.deepcopy(manifest)
    files=mutant["compiled_exec_units"]["source_filenames"]
    left=next(v for v in files if v["filename"]=="left-origin.py")
    right=next(v for v in files if v["filename"]=="right-origin.py")
    left["filename"],right["filename"]=right["filename"],left["filename"]
    try:verify(pe,mutant,wanted)
    except AssertionError:pass
    else:raise AssertionError("未拒绝具名代码单元注册冒用")
    print("NATIVE_COMPILE_PE",*counts)
