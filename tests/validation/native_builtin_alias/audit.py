"""核验真实 ILC 的导入与已发行独立正文，不使用报告中声明的身份作为唯一证据。"""
import hashlib,json,pathlib,sys
pe=json.loads(pathlib.Path(sys.argv[1]).read_bytes())
doc=json.loads(next(pathlib.Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
table=doc["compiled_exec_units"]
files={x["id"]:x["filename"] for x in table["source_filenames"]}
modes=set(table.get("expression_slots",[]))
slots={x["id"]:x for x in table["units"]}
if sys.argv[3]=="full":
    texts={
        ("value=quantity*unit\ndef total(n):\n    return price+n","order-rule.py",False),
        ("value=0","order-rule.py",False),
        ("signal * gain + offset","sensor-rule.py",True),
        ("base=quantity+2","<string>",False),
        ("result = quantity + 4","<string>",False),
        ("captured = quantity + 9","<string>",False),
    }
else:
    texts={("x=offset+8","<string>",False)}
# 既有 pass bootstrap 可能走静态旧 ABI，不要求它必作独立登记。
expected={(hashlib.sha256(t.encode()).hexdigest(),f,e) for t,f,e in texts}
actual={(u["source_sha256"],files[id],id in modes) for id,u in slots.items()}
assert expected<=actual<=expected|{(hashlib.sha256(b"pass").hexdigest(),"<string>",False)}
assert not any(module.get("name")=="builtins" for module in doc["modules"])
methods={m["Name"]:m["IL"] for m in pe["Methods"]}
seen=set(); imports=[]; from_imports=[]; dispatches=[]
for name,ops in methods.items():
    for i,x in enumerate(ops):
        arg=x["Arg"]
        if x["Op"]=="ldstr" and isinstance(arg,str):
            assert not arg.startswith("@imported-"),(name,arg)
            if arg in ("@exec-unit","@compile-unit"):dispatches.append((name,arg))
        if x["Op"]!="call" or not isinstance(arg,str):continue
        if "PyModules::Import[" in arg and i and ops[i-1]["Op"]=="ldstr" and ops[i-1]["Arg"]=="builtins":imports.append(name)
        if "PyModules::ImportAttr[" in arg and i>=2 and [(v["Op"],v["Arg"]) for v in ops[i-2:i]][0]==("ldstr","builtins"):
            assert ops[i-1]["Op"]=="ldstr" and ops[i-1]["Arg"] in ("exec","compile","eval")
            from_imports.append((name,ops[i-1]["Arg"]))
        if "PyExecUnits::Register" not in arg:continue
        named="RegisterNamed[" in arg or "RegisterExpression[" in arg
        seq=ops[i-(5 if named else 4):i]
        slot=int(seq[0]["Arg"]);assert slot not in seen
        assert ("RegisterExpression[" in arg)==(slot in modes)
        assert (seq[1]["Arg"] if named else "<string>")==files[slot]
        target=seq[-2]["Arg"];desc=slots[slot]["init"]
        assert seq[-2]["Op"]=="ldftn" and target.startswith(desc["owner"]+"::"+desc["name"]+"[")
        assert [k for k in methods if k.startswith(desc["owner"]+"::")][slots[slot]["init_slot"]]==target
        seen.add(slot)
assert seen==set(slots)
assert any(tag=="@exec-unit" for _,tag in dispatches)
if sys.argv[3]=="full":
    assert len(imports)>=3 and {attr for _,attr in from_imports}=={"exec","compile","eval"}
    assert any(tag=="@compile-unit" for _,tag in dispatches)
else:
    assert not imports and [attr for _,attr in from_imports]==["exec"]
print("ACTUAL_IMPORTED_ALIAS_PE",len(seen),len(imports),len(from_imports),len(dispatches))
