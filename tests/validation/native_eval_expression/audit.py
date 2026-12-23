"""真实 ILC PE、发行 mode 和源码字节的独立交叉认证。"""
import ast,hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[2])
m=json.loads(next(root.rglob("ryupy-artifact.json")).read_bytes())["compiled_exec_units"]
pe=json.loads(pathlib.Path(sys.argv[1]).read_bytes())
methods={x["Name"]:x["IL"] for x in pe["Methods"]}
def wanted(path):
    out=set()
    for c in ast.walk(ast.parse(path.read_text())):
        if not isinstance(c,ast.Call) or not isinstance(c.func,ast.Name) or c.func.id!="compile" or len(c.args)!=3:continue
        source,file,mode=c.args
        if not isinstance(file,ast.Constant) or not isinstance(mode,ast.Constant):continue
        branches=[source.body,source.orelse] if isinstance(source,ast.IfExp) else [source]
        for leaf in branches:
            assert isinstance(leaf,ast.Constant)
            out.add((hashlib.sha256(leaf.value.encode()).hexdigest(),file.value,mode.value))
    return out
files={x["id"]:x["filename"] for x in m["source_filenames"]}
slots={x["id"]:x for x in m["units"]}
expression=set(m["expression_slots"])
assert {(x["source_sha256"],files[n],"eval" if n in expression else "exec") for n,x in slots.items() if files[n]!="<string>"}==wanted(pathlib.Path(sys.argv[3]))
seen=set()
for caller,ops in methods.items():
    for i,x in enumerate(ops):
        target=x["Arg"]
        if x["Op"]!="call" or not isinstance(target,str) or "PyExecUnits::Register" not in target:continue
        named="RegisterNamed[" in target or "RegisterExpression[" in target
        shape=ops[i-(5 if named else 4):i]
        slot=int(shape[0]["Arg"]);assert slot not in seen
        actual_expr="RegisterExpression[" in target
        assert actual_expr==(slot in expression)
        assert (shape[1]["Arg"] if named else "<string>")==files[slot]
        assert shape[-2]["Op"]=="ldftn"
        init=shape[-2]["Arg"];expected=slots[slot]["init"]
        assert init.startswith(expected["owner"]+"::"+expected["name"]+"[")
        owner=[k for k in methods if k.startswith(expected["owner"]+"::")]
        assert owner[slots[slot]["init_slot"]]==init
        markers=[q for q in methods[init] if q["Op"]=="ldstr" and q["Arg"]=="@eval-result"]
        assert len(markers)==int(actual_expr),(slot,markers)
        seen.add(slot)
assert seen==set(slots)
print("ACTUAL_EXPRESSION_MODE_PE",len(slots),len(expression))
