"""校验实际 ILC 文件中的真代码委托与单次 getter capture / 派发，不以 Python 名字作为证据。"""
import hashlib,json,pathlib,sys
pe=json.loads(pathlib.Path(sys.argv[1]).read_bytes())
doc=json.loads(next(pathlib.Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
table=doc["compiled_exec_units"]
files={x["id"]:x["filename"] for x in table["source_filenames"]}
modes=set(table.get("expression_slots",[]))
slots={x["id"]:x for x in table["units"]}
if sys.argv[3]=="full":
    texts={
        ("balance = units * rate","<string>",False),
        ("tax = price + delta","financial-rule.py",False),
        ("tax = 0","financial-rule.py",False),
        ("quantity * price","quote.py",True),
        ("again = units + 1","<string>",False),
    }
else:
    texts={("result = amount * 3","<string>",False)}
# bootstrap pass 可继续使用旧 ABI；不强迫它走独立单元。
expected={(hashlib.sha256(t.encode()).hexdigest(),f,e) for t,f,e in texts}
actual={(u["source_sha256"],files[i],i in modes) for i,u in slots.items()}
assert expected<=actual<=expected|{(hashlib.sha256(b"pass").hexdigest(),"<string>",False)}
assert not any(m.get("name")=="builtins" for m in doc["modules"])
methods={m["Name"]:m["IL"] for m in pe["Methods"]}
seen=set();captures=[]
for method,ops in methods.items():
    tags=[x["Arg"] for x in ops if x["Op"]=="ldstr" and isinstance(x["Arg"],str)]
    if "@getattr-code-target" in tags:
        assert tags.count("@getattr-code-target")==1
        markers=[t for t in tags if t in ("@exec-unit","@compile-unit","@getattr-eval-call")]
        assert markers and tags.index("@getattr-code-target")<min(tags.index(t) for t in markers),(method,tags)
        captures.append((method,markers))
    if ("_raw[" in method or "_implicit[" in method):
        assert "@getattr-code-target" not in tags
    for n,x in enumerate(ops):
        arg=x["Arg"]
        if x["Op"]!="call" or not isinstance(arg,str) or "PyExecUnits::Register" not in arg:continue
        named="RegisterNamed[" in arg or "RegisterExpression[" in arg
        seq=ops[n-(5 if named else 4):n]
        idx=int(seq[0]["Arg"]);assert idx not in seen
        assert ("RegisterExpression[" in arg)==(idx in modes)
        assert (seq[1]["Arg"] if named else "<string>")==files[idx]
        target=seq[-2]["Arg"];desc=slots[idx]["init"]
        assert seq[-2]["Op"]=="ldftn" and target.startswith(desc["owner"]+"::"+desc["name"]+"[")
        assert [k for k in methods if k.startswith(desc["owner"]+"::")][slots[idx]["init_slot"]]==target
        seen.add(idx)
assert seen==set(slots)
if sys.argv[3]=="full":
    assert len(captures)==4
    assert sorted(len(x[1]) for x in captures)==[1,1,1,2]
    assert {tag for _,tags in captures for tag in tags}=={"@exec-unit","@compile-unit","@getattr-eval-call"}
else:
    assert len(captures)==1 and captures[0][1]==["@exec-unit"]
print("ACTUAL_GETATTR_CAPTURE_PE",len(seen),len(captures),captures)
