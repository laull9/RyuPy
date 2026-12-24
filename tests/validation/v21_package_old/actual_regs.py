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
