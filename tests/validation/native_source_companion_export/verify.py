import hashlib,json,pathlib,shutil,subprocess,sys
root,work,cli,audit,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
def run(args,cwd=None,env=None):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL",args[0],r.returncode,r.stdout,r.stderr,flush=True)
    return r.returncode,r.stdout,r.stderr
def ok(args,cwd=None,env=None):
    c,o,e=run(args,cwd,env);assert c==0,(args,c,o,e);return o,e
def loc(i,prefix):
    op=i["Op"]
    if op.startswith(prefix+".") and op[-1].isdigit():return int(op[-1])
    return i["Arg"] if op in (prefix,prefix+".s") else None
def call(i,name):
    return i["Op"]=="call" and name in str(i["Arg"])
def field_to_local(il,at,slot):
    stores=[j for j,x in enumerate(il[:at]) if loc(x,"stloc")==slot]
    assert len(stores)==1,(slot,stores)
    j=stores[0];assert il[j-1]["Op"]=="ldsfld",(il[j-1],il[j])
    return il[j-1]["Arg"]
def pe_check(asm_path,label):
    d=json.loads(subprocess.check_output(["dotnet",audit,asm_path]));rows=d["Methods"]
    setters=[m for m in rows if "__mod_set_0" in m["Name"]];assert len(setters)==1
    setter=setters[0]["IL"]
    def setter_arm(name):
        hits=[j for j,i in enumerate(setter) if i["Op"]=="ldstr" and i["Arg"]==name]
        assert len(hits)==1,(label,name,hits)
        j=hits[0];guard=next(k for k in range(j+1,len(setter)) if setter[k]["Op"].startswith("brfalse"))
        end=next(k for k in range(guard+1,len(setter)) if setter[k]["Op"]=="ret")
        return setter[guard+1:end]
    variants=[m for m in rows if "$source_proof$" in m["Name"]]
    issues=[m for m in rows if "::m0_issue[" in m["Name"]]
    assert len(issues)==1,(label,issues);il=issues[0]["IL"]
    if label=="lexical_alias":
        assert not variants and not any(i["Op"]=="ldstr" and str(i["Arg"]).startswith("@compile-generated-unit") for m in rows for i in m["IL"])
        print("ACTUAL_NO_PROOF_LEXICAL_WRITE",label,flush=True)
        return
    op="@compile-generated-unit" if label=="direct" else "@source-companion-guard"
    index=next(j for j,i in enumerate(il) if i["Op"]=="ldstr" and i["Arg"]==op)
    finish=next(j for j,i in enumerate(il) if j>index and call(i,"PyOps::CallBuiltin["))
    stores=[j for j in range(index,finish) if il[j]["Op"]=="stelem"]
    if label=="direct":
        assert len(variants)==0 and len(stores)==8
        pairs=[("builder",field_to_local(il,index,loc(il[stores[7]-1],"ldloc")))]
    else:
        assert len(variants)==1 and len(stores)==6
        pairs=[("bridge",field_to_local(il,index,loc(il[stores[1]-1],"ldloc"))),("builder",field_to_local(il,index,loc(il[stores[5]-1],"ldloc")))]
    roots=[m for m in rows if "::m0___module_main[" in m["Name"]];assert len(roots)==1,(label,roots)
    init=roots[0]["IL"]
    proven=set()
    for name,receipt in pairs:
        arm=setter_arm(name)
        fields=[j for j,i in enumerate(arm) if i["Op"]=="stsfld"]
        assert len(fields)==2,(label,name,arm)
        public=arm[fields[0]]["Arg"];clear=fields[1]
        assert arm[clear]["Arg"]==receipt and arm[clear-1]["Op"]=="ldnull" and public!=receipt,(label,name,arm,receipt)
        writes=[j for j,i in enumerate(init) if i["Op"]=="stsfld" and i["Arg"]==receipt]
        assert len(writes)==2,(label,name,writes)
        reset,publish=writes
        assert init[reset-1]["Op"]=="ldnull"
        assert init[publish-2]["Op"]=="stsfld" and init[publish-2]["Arg"]==public
        assert init[publish-4]["Op"]=="stsfld"
        ordinary=init[publish-4]["Arg"];assert ordinary not in (receipt,public)
        local=loc(init[publish-1],"ldloc")
        assert local is not None and loc(init[publish-3],"ldloc")==local and loc(init[publish-5],"ldloc")==local
        assert all(i["Arg"]!=ordinary for i in arm if i["Op"]=="stsfld")
        proven.add(name)
        print("ACTUAL_RECEIPT_SETTER",label,name,"public",public,"ordinary",ordinary,"proof",receipt,"store",arm[fields[0]]["Offset"],"clear",arm[clear]["Offset"],"reset",init[reset]["Offset"],"definition",init[publish]["Offset"],"local",local,flush=True)
    for name in (("bridge","issue") if label=="direct" else ("issue",)):
        arm=setter_arm(name);assert sum(i["Op"]=="stsfld" for i in arm)==1,(label,name,arm)
    if label=="same_ref":
        arm=setter_arm("ordinary");assert sum(i["Op"]=="stsfld" for i in arm)==1
        print("ACTUAL_UNPROVEN_ORDINARY_SETTER",label,[(i["Op"],i["Arg"]) for i in arm],flush=True)
events_direct="['builder']"
events_bridge="['builder', 'bridge']"
replacement="('replacement compile', 'exported.generated.py', 'exec')"
expected={
"wrapper":f"initial compiled 11 {events_bridge}\nreplacement actual ['builder', 'replacement wrapper']\nrestored wrapper refused {events_bridge}\n",
"generator":f"initial compiled 11 {events_bridge}\nreplacement actual ['replacement builder', 'bridge', {replacement}]\nsame text replacement refused ['replacement builder', 'bridge']\nrestored builder refused {events_bridge}\n",
"direct":f"initial compiled 11 {events_direct}\nreplacement actual ['replacement builder', {replacement}]\nsame text replacement refused ['replacement builder']\nrestored builder refused {events_direct}\n",
"same_ref":f"initial compiled 11 {events_bridge}\nordinary unrelated 6\nsame reference builder write refused {events_bridge}\nsame reference bridge write refused {events_bridge}\nordinary calls after receipt revoked ['builder', 'bridge', {replacement}]\n",
"same_ref_wrapper":f"initial compiled 11 {events_bridge}\nsame reference wrapper write refused {events_bridge}\nordinary wrapper after receipt revoked ['bridge', {replacement}]\n",
"callback_wrapper":f"already frozen compiled 11 ['callback', 'same object write', 'builder', 'bridge']\nnext fresh capture refused ['callback', 'builder', 'bridge']\nreplacement after revocation ['callback', 'builder', 'bridge', {replacement}]\n",
"callback_builder":f"already frozen compiled 11 ['callback', 'same object write', 'builder', 'bridge']\nnext fresh capture refused ['callback', 'builder', 'bridge']\nreplacement after revocation ['callback', 'builder', 'bridge', {replacement}]\n",
}
paths={k:root/"tests/validation/native_source_companion_export"/(k+".py") for k in ("wrapper","generator","same_ref","same_ref_wrapper","delete_probe","callback_wrapper","callback_builder")}
paths["direct"]=root/"tests/validation/native_source_generator_export/generator.py"
paths["lexical_alias"]=root/"tests/validation/native_source_generator/rebound_entry.py"
# priority: original three real red controls then same-reference / frozen-current-callback and native deletion boundaries.
for label in ("direct","wrapper","generator","same_ref","same_ref_wrapper","callback_wrapper","callback_builder","delete_probe","lexical_alias"):
    src=paths[label];d=work/label;d.mkdir();f=d/(label+".py");shutil.copyfile(src,f);print("EXACT_SOURCE",label,hashlib.sha256(f.read_bytes()).hexdigest(),flush=True)
    if label!="lexical_alias":
        a,e=ok([cp39,"-EBS",f]);assert not e
        b,e=ok([cp312,"-EBS",f]);assert a==b and not e
    def native(args,cwd,env=None):
        c,o,e=run(args,cwd,env);assert c==0 and not e
        if label in expected:assert o==expected[label].encode(),(label,o,expected[label])
        elif label=="delete_probe":
            assert o in [f"initial compiled 11 {events_bridge}\nlegacy deletion rejected\nafter rejected deletion compiled 11 {events_bridge}\n".encode(),f"initial compiled 11 {events_bridge}\nactual deletion succeeded\nrestored after deletion refused {events_bridge}\n".encode()],(label,o)
        elif label=="lexical_alias":
            assert o.count(b"dynamic builder refused")==3 and o.count(b"actual replacements")==3,(label,o)
        return o,e
    jit=native([cli,"--native","run",f],d)
    target=d/"out";ok([cli,"--native","build",f,"--onefile","-o",target],d)
    rsp=list((target/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
    refs=[x.strip().removeprefix("-r:").strip('"') for x in rsp[0].read_text().splitlines()]
    actual=[pathlib.Path(x) for x in refs if x.endswith("/"+label+".dll")];assert len(actual)==1 and actual[0].is_file()
    pe_check(actual[0],label);print("ACTUAL_ILC_HASH",label,hashlib.sha256(actual[0].read_bytes()).hexdigest(),hashlib.sha256(rsp[0].read_bytes()).hexdigest(),flush=True)
    moved=work/("moved-"+label);moved.mkdir();app=moved/"app"
    exe=target/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
    shutil.copy2(exe,app);shutil.rmtree(d)
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    assert native([app],moved/"empty",env)==jit
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_RECEIPT_MOVED",label,hashlib.sha256(app.read_bytes()).hexdigest(),len(jit[0]),flush=True)
print("ALL_ACTUAL_RECEIPT_MUTATION_PHYSICAL_GUARDS_COMPLETE")
