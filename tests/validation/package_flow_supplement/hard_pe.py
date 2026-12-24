def callarg(row,name,owner="PyModules"):
    return row["Op"]=="call" and str(row["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime."+owner+"::"+name+"[")
def ldftn(row):
    assert row["Op"]=="ldftn" and str(row["Arg"]).startswith("RyuPy.Generated.Module::"),row
    return row["Arg"]
def newobj(row,kind):
    assert row["Op"]=="newobj" and str(row["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime."+kind+"::.ctor["),row
def registrations(data):
    regs={}; seals={}; methods={m["Name"]:m for m in data["Methods"]}
    for method in data["Methods"]:
        il=method["IL"]
        if "::__init_functions[" not in method["Name"]:continue
        for i,x in enumerate(il):
            regtype=next((k for k in ("RegisterSourceLocated","RegisterRetryAwareSourceLocated","RegisterCallableRetrySourceLocated") if callarg(x,k)),None)
            if regtype:
                t=il[i-16:i]
                assert len(t)==16 and [v["Op"] for v in t[:5]]==["ldstr","ldstr","ldstr","ldc.i8","ldstr"],(method["Name"],t)
                owner,pkg,file,kind,where=(v["Arg"] for v in t[:5])
                assert owner not in regs and t[7]["Op"]==t[10]["Op"]==t[13]["Op"]=="ldnull",t
                init,getter,setter=[ldftn(t[j]) for j in (8,11,14)]
                for j,k in [(9,"PyModuleInit"),(12,"PyModuleGet"),(15,"PyModuleSet")]:newobj(t[j],k)
                assert init in methods and getter in methods and setter in methods,(init,getter,setter)
                regs[owner]={"package":pkg,"file":file,"kind":int(kind),"where":where,"init":init,"getter":getter,"setter":setter,"registration":regtype}
            if callarg(x,"SealHardNamedSource"):
                t=il[i-4:i]
                assert t[0]["Op"]=="ldstr" and t[1]["Op"]=="ldnull",t
                owner=t[0]["Arg"];init=ldftn(t[2]);newobj(t[3],"PyModuleInit")
                assert owner in regs and init==regs[owner]["init"] and owner not in seals,(t,regs)
                seals[owner]=init
    return regs,seals,methods

def local_index(v,op):
    if v["Op"] in (op,op+".s"):return int(v["Arg"])
    assert v["Op"] in (op+".0",op+".1",op+".2",op+".3"),v
    return int(v["Op"][-1])

def ldc(v):
    if v["Op"] in ("ldc.i4","ldc.i4.s"):return int(v["Arg"])
    assert v["Op"].startswith("ldc.i4.") and v["Op"][-1].isdigit(),v
    return int(v["Op"][-1])

def array_back(il,i):
    indexed=[]
    while i>=3 and il[i]["Op"] in ("stelem","stelem.ref"):
        assert il[i-1]["Op"]=="ldstr" and il[i-3]["Op"]=="dup",il[i-3:i+1]
        indexed.append((ldc(il[i-2]),il[i-1]["Arg"]));i-=4
    assert i>=1 and il[i]["Op"]=="newarr" and ldc(il[i-1])==len(indexed),il[max(0,i-3):i+1]
    assert [k for k,_ in indexed]==list(range(len(indexed)-1,-1,-1)),indexed
    return i-2,[v for _,v in reversed(indexed)]

def hard_read_store(data,owner,alias,field,hard):
    regs,seals,methods=registrations(data);reg=regs[owner]
    il=methods[reg["init"]]["IL"]
    mode,target,raw,member,names,absent=hard[:6]
    level=hard[6] if len(hard)>6 else 1
    normal=[i for i,v in enumerate(il) if callarg(v,"PrepareHardNamedFromList")]
    relative=[i for i,v in enumerate(il) if callarg(v,"PrepareHardRelativeFromList")]
    if mode=="relative":
        assert not normal and len(relative)==1,(owner,normal,relative)
        prep=relative[0];t=il[prep-3:prep]
        assert t[0]["Op"]=="ldnull" and ldftn(t[1])==reg["getter"],(owner,t,reg)
        newobj(t[2],"PyModuleGet")
        i=prep-4;assert il[i]["Op"]=="ldstr",il[i]
        rows=[row.split("\t",1) for row in il[i]["Arg"].split("\n")]
        assert all(len(row)==2 and row[0] for row in rows),rows
        choices={name:missing.split(",") if missing else [] for name,missing in rows}
        expected=hard[7] if len(hard)>7 else [target]
        assert len(choices)==len(rows) and set(choices)==set(expected) and choices[target]==absent,(target,rows,expected)
        assert all(name in regs and name in seals and regs[name]["kind"]==reg["kind"] and not missing
                   for name,missing in choices.items()),(choices,regs,seals)
        print("ACTUAL_RELATIVE_CANDIDATE_WIRE",owner,choices,target,flush=True)
        i,actual=array_back(il,i-1)
        assert actual==names and il[i]["Op"]=="ldc.i8" and int(il[i]["Arg"])==level and il[i-1]["Op"]=="ldstr" and il[i-1]["Arg"]==raw and il[i-2]["Op"]=="ldstr" and il[i-2]["Arg"]==owner,(owner,actual,il[i-3:i+1])
        assert owner in seals and target in seals,(owner,seals)
    else:
        assert not relative and len(normal)==1,(owner,normal,relative)
        prep=normal[0];i,missing=array_back(il,prep-1);i,actual=array_back(il,i)
        assert actual==names and missing==absent and il[i]["Op"]=="ldstr" and il[i]["Arg"]==target,(owner,missing,actual,il[i])
        assert target in seals and all(target+"."+n in seals for n in names if n not in absent),(owner,seals)
    read=[i for i,v in enumerate(il) if callarg(v,"ReadHardNamedFromList")]
    receipt=local_index(il[prep+1],"stloc")
    assert len(read)==len(names) and prep<read[0] and all(local_index(il[i-2],"ldloc")==receipt and il[i-1]["Op"]=="ldstr" for i in read)
    assert [il[i-1]["Arg"] for i in read]==names,(owner,read,names)
    chosen=read[names.index(member)];store=chosen+1
    if il[store]["Op"].startswith("stloc"):
        temp=local_index(il[store],"stloc");store+=1
        assert local_index(il[store],"ldloc")==temp,(owner,il[chosen:store+2])
        store+=1
    assert il[store]["Op"]=="stsfld" and il[store]["Arg"]==field,(owner,alias,field,il[chosen:store+3])
    if len(read)>1 and chosen!=read[-1]:assert store<read[names.index(member)+1],(owner,store,read)
    for o in [target]+([owner] if mode=="relative" else [target+"."+n for n in names if n not in absent]):
        assert regs[o]["kind"] in (1,2) and regs[o]["kind"]==regs[target]["kind"],(o,regs[o],regs[target])
    print("ACTUAL_HARD_ALIAS_RECEIPT",mode,owner,target,raw,names,absent,"same_init",reg["init"],"prepare",il[prep]["Offset"],"reads",[il[i]["Offset"] for i in read],"same_value_store",il[store]["Offset"],"field",field,"kind",regs[target]["kind"],flush=True)
    return store

def instance_owner(data,expected):
    regs,seals,methods=registrations(data);instances={}
    for m in methods.values():
        if "::__init_functions[" not in m["Name"]:continue
        il=m["IL"]
        for i,x in enumerate(il):
            if callarg(x,"RegisterInstanceSourceLocated"):
                t=il[i-9:i];assert len(t)==9 and t[0]["Op"]=="ldstr" and t[6]["Op"]=="ldnull",t
                owner=t[0]["Arg"];execute=ldftn(t[7]);newobj(t[8],"PyModuleExecute")
                assert owner not in regs and owner not in instances and execute in methods,(owner,regs,instances)
                instances[owner]=execute
    assert set(instances)=={expected} and "__main__" in regs and not seals,(instances,regs,seals)
    print("ACTUAL_INDEPENDENT_INSTANCE",instances,"ordinary_alias_owner",regs["__main__"]["init"],flush=True)
    return instances,regs,methods

def linked_namespace_capture(data):
    hits=[]
    for method in data["Methods"]:
        il=method["IL"]
        for i,x in enumerate(il):
            if x["Op"]=="call" and str(x["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime.") and "CaptureLinkedNamespaceValue[" in str(x["Arg"]):
                t=il[max(0,i-12):i]
                hits.append((method["Name"],x["Offset"],x["Arg"],[(v["Op"],v["Arg"]) for v in t]))
    print("ACTUAL_LINKED_NAMESPACE_CAPTURE",hits,flush=True)
    return hits
