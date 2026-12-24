"""实际生成CIL：注册target的getter/setter和initializer必须引用同一动态字段。"""
import json,re,subprocess
from hard_pe import hard_read_store

def call(op,member):
    return op["Op"]=="call" and member in str(op["Arg"])

def check_slot(pe,reader,owner,alias,initial,before=True,current_function=False,expected_registration=None,star_count=1,hard=None,expect_live_update=True):
    data=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)]))
    methods={m["Name"]:m for m in data["Methods"]}
    init_functions,=[m for m in methods.values() if "::__init_functions[" in m["Name"]]
    registrations=[]
    il=init_functions["IL"]
    for i,row in enumerate(il):
        if not any(call(row,"PyModules::"+name+"[") for name in
                   ("RegisterSourceLocated","RegisterRetryAwareSourceLocated","RegisterCallableRetrySourceLocated")):
            continue
        tail=il[i-16:i]
        if tail[0]["Op"]=="ldstr" and tail[0]["Arg"]==owner:
            assert tail[7]["Op"]=="ldnull" and tail[8]["Op"]=="ldftn" and tail[9]["Op"]=="newobj" and "PyModuleInit::.ctor" in tail[9]["Arg"]
            assert tail[10]["Op"]=="ldnull" and tail[11]["Op"]=="ldftn" and tail[12]["Op"]=="newobj" and "PyModuleGet::.ctor" in tail[12]["Arg"]
            assert tail[13]["Op"]=="ldnull" and tail[14]["Op"]=="ldftn" and tail[15]["Op"]=="newobj" and "PyModuleSet::.ctor" in tail[15]["Arg"]
            registrations.append((tail[8]["Arg"],tail[11]["Arg"],tail[14]["Arg"],row["Arg"]))
    actual_init,actual_get,actual_set,registration=registrations[0];assert len(registrations)==1
    if expected_registration is not None: assert "PyModules::"+expected_registration+"[" in registration,registration
    setter=methods[actual_set]["IL"]
    branch=[]
    for i,row in enumerate(setter):
        if row["Op"]!="ldstr" or row["Arg"]!=alias or i+5>=len(setter):continue
        if setter[i-1]["Op"]!="ldarg.1" or setter[i+1]["Op"]!="call" or "SameName" not in str(setter[i+1]["Arg"]):continue
        assert setter[i+2]["Op"] in ("brfalse","brfalse.s") and setter[i+3]["Op"]=="ldarg.2"
        assert setter[i+4]["Op"]=="stsfld" and setter[i+5]["Op"]=="ret"
        field=setter[i+4]["Arg"]
        assert field.endswith(":[System.Runtime]System.Object"),field
        branch.append(field)
    assert len(branch)==1,(owner,alias,branch)
    field=branch[0]
    getter=methods[actual_get]["IL"]
    relevant=[]
    for i,row in enumerate(getter):
        if row["Op"]!="ldstr" or row["Arg"]!=alias or i+7>=len(getter):continue
        if getter[i-1]["Op"]!="ldarg.0" or getter[i+1]["Op"]!="call" or "SameName" not in str(getter[i+1]["Arg"]):continue
        assert getter[i+2]["Op"] in ("brfalse","brfalse.s")
        assert getter[i+3]["Op"]=="ldsfld" and getter[i+3]["Arg"]==field
        assert getter[i+4]["Op"]=="ldstr" and getter[i+4]["Arg"]==owner
        assert getter[i+5]["Op"]=="ldstr" and getter[i+5]["Arg"]==alias
        assert getter[i+6]["Op"]=="call" and "PyModules::LoadAttribute[" in str(getter[i+6]["Arg"])
        assert getter[i+7]["Op"]=="ret"
        relevant.append(i)
    assert len(relevant)==1,(owner,alias,relevant)
    body=methods[actual_init]["IL"]
    star=[i for i,row in enumerate(body) if any(call(row,"PyModules::"+member+"[") for member in
         ("ImportAnnotationFlowStar","ImportFlowStar","ImportHiddenFlowStar","ImportStar","ImportPackageFlowStar"))]
    assert len(star)==star_count,(owner,star)
    stores=[]
    if hard:
        stores=[hard_read_store(data,owner,alias,field,hard)]
    else:
        for i,row in enumerate(body):
            if row["Op"]!="stsfld" or row["Arg"]!=field or body[i-1]["Op"]=="ldnull":continue
            prior=body[max(0,i-15):i]
            if not any(x["Op"]=="ldstr" and x["Arg"]==initial for x in prior):continue
            if not any(call(x,"PyModules::Import[") or call(x,"PyModules::ImportAttr[") or call(x,"PyModules::ImportRoot[") for x in prior):continue
            stores.append(i)
    assert len(stores)==1,(owner,alias,stores)
    # 新最终槽合同：除初始化清空、已认证普通直接导入和实际setter外，不可再写此字段。
    init_value_stores=[i for i,row in enumerate(body) if row["Op"]=="stsfld" and row["Arg"]==field and body[i-1]["Op"]!="ldnull"]
    assert init_value_stores==stores,(owner,alias,init_value_stores,stores)
    all_writers={m["Name"] for m in methods.values() if any(o["Op"]=="stsfld" and o["Arg"]==field for o in m["IL"])}
    assert all_writers=={actual_init,actual_set},(owner,alias,all_writers)
    print("ACTUAL_FIELD_WRITERS",owner,alias,all_writers,init_value_stores,flush=True)
    assert (stores[0]<star[0])==before,(owner,stores,star)
    if star_count==3 and expect_live_update:
        updates=[i for i,row in enumerate(body) if call(row,"PyPic::SetAttr[") and star[1]<i<star[2]]
        assert len(updates)==1,(owner,updates,star)
        print('ACTUAL_LIVE_SOURCE_MUTATION',body[updates[0]],flush=True)
    if current_function:
        reads=[m["Name"] for m in methods.values() if re.search(r"::m\d+_current\[",m["Name"]) and any(o["Op"]=="ldsfld" and o["Arg"]==field for o in m["IL"])]
        assert len(reads)==1,reads
    else:
        reads=[]
    print("ACTUAL_ALIAS_SLOT",owner,alias,field,"actual registration",registration,"actual getter",actual_get,"setter",actual_set,"init",actual_init,"direct",body[stores[0]]["Offset"],"star",body[star[0]]["Offset"],"reads",reads,flush=True)

    return field
