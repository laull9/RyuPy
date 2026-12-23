"""独立读真实 ILC 方法与 typed Capture Store/Read；隐藏 owner 必须来自同一实际注册初始化委托。"""
import hashlib,json,pathlib,sys
pe=json.loads(pathlib.Path(sys.argv[1]).read_bytes())
doc=json.loads(next(pathlib.Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
table=doc["compiled_exec_units"];files={x["id"]:x["filename"] for x in table["source_filenames"]}
slots={x["id"]:x for x in table["units"]};modes=set(table.get("expression_slots",[]))
full=sys.argv[3]=="full"
if full:
    texts={("result = base + delta","<string>",False),("value = quantity * rate","order-rule.py",False),("value=0","order-rule.py",False),("quantity * rate + offset","quote.py",True),("initial = 27","<string>",False)}
else:
    texts={("result = 12","<string>",False)}
expected={(hashlib.sha256(t.encode()).hexdigest(),f,e) for t,f,e in texts}
actual={(u["source_sha256"],files[i],i in modes) for i,u in slots.items()}
assert expected<=actual<=expected|{(hashlib.sha256(b"pass").hexdigest(),"<string>",False)}
methods={m["Name"]:m["IL"] for m in pe["Methods"]}
seen=set();origins=[];captures=[];reads=[];module_exec=[]
for method,ops in methods.items():
    for i,x in enumerate(ops):
        arg=x["Arg"]
        if x["Op"]=="ldstr" and isinstance(arg,str):
            assert not arg.startswith("@persistent-alias-"),(method,arg)
        if x["Op"]!="call" or not isinstance(arg,str):continue
        if "PyModules::RegisterInstanceSourceLocated[" in arg:
            assert ops[i-2]["Op"]=="ldftn";origins.append(ops[i-2]["Arg"])
        if "PyExecUnits::ModuleTop[" in arg:module_exec.append(method)
        if "PyPersistentBuiltinAlias::Store[" in arg or "PyPersistentBuiltinAlias::Read[" in arg:
            store="::Store[" in arg
            group=ops[i-(7 if store else 6):i]
            assert group[0]["Op"].startswith("ldarg") and group[1]["Op"]=="ldnull" and group[2]["Op"]=="ldftn" and group[3]["Op"]=="newobj" and "PyModuleExecute::.ctor" in group[3]["Arg"],group
            assert group[-2]["Op"]==group[-1]["Op"]=="ldstr"
            if store:
                assert group[-3]["Op"].startswith("ldloc") and group[2]["Arg"]==method
                captures.append((method,group[2]["Arg"],group[-2]["Arg"],group[-1]["Arg"]))
            else:reads.append((method,group[2]["Arg"],group[-2]["Arg"],group[-1]["Arg"]))
        if "PyExecUnits::Register" not in arg:continue
        named="RegisterNamed[" in arg or "RegisterExpression[" in arg; seq=ops[i-(5 if named else 4):i]
        idx=int(seq[0]["Arg"]);assert idx not in seen
        assert ("RegisterExpression[" in arg)==(idx in modes)
        assert (seq[1]["Arg"] if named else "<string>")==files[idx]
        target=seq[-2]["Arg"];desc=slots[idx]["init"]
        assert seq[-2]["Op"]=="ldftn" and target.startswith(desc["owner"]+"::"+desc["name"]+"[")
        assert [k for k in methods if k.startswith(desc["owner"]+"::")][slots[idx]["init_slot"]]==target
        seen.add(idx)
assert seen==set(slots)
[owner]=set(x[1] for x in captures+reads);assert origins.count(owner)==1
assert module_exec==[owner]
if full:
    assert {(x[2],x[3]) for x in captures}=={("launch","exec"),("freeze","compile"),("resolve","eval")}
    assert sorted((x[2],x[3]) for x in reads)==[("freeze","compile"),("freeze","compile"),("launch","exec"),("launch","exec"),("resolve","eval")]
else:
    assert [(x[2],x[3]) for x in captures]==[("launch","exec")]
    assert [(x[2],x[3]) for x in reads]==[("launch","exec")]
print("ACTUAL_PERSISTENT_ALIAS_PE",len(seen),len(captures),len(reads),owner)
