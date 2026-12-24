"""Verify actual per-site registration seals, lexical getter, direct relative source and publication mode PE."""
import ast
from hard_pe import registrations,callarg,ldftn,newobj,array_back

def site_offset(script,raw,occurrence):
    lines=script.encode("utf-8").splitlines(keepends=True)
    matches=[n for n in ast.parse(script).body if isinstance(n,ast.ImportFrom) and n.level==1 and n.module==raw and len(n.names)==1 and n.names[0].name=="*"]
    n=matches[occurrence]
    return sum(len(line) for line in lines[:n.lineno-1])+n.col_offset

def audit_package_sites(data,rows,expected,files,phase):
    regs,hard_seals,methods=registrations(data)
    real={};calls=[]
    for m in methods.values():
        il=m["IL"]
        for i,x in enumerate(il):
            if callarg(x,"SealPackageFlowSite"):
                assert "::__init_functions[" in m["Name"],m["Name"]
                t=il[i-10:i]
                assert [v["Op"] for v in t]==["ldstr","ldnull","ldftn","newobj","ldc.i8","ldstr","ldnull","ldftn","newobj","ldc.i8"],t
                owner=t[0]["Arg"];source=t[5]["Arg"];site=int(t[4]["Arg"]);mode=int(t[9]["Arg"])
                assert ldftn(t[2])==regs[owner]["init"] and ldftn(t[7])==regs[source]["init"],(t,regs)
                newobj(t[3],"PyModuleInit");newobj(t[8],"PyModuleInit")
                assert regs[owner]["package"]==owner and regs[source]["package"]==owner and regs[owner]["file"]=="__init__.py" and regs[source]["file"]!="__init__.py",(owner,source,regs)
                assert regs[owner]["kind"]==regs[source]["kind"]==(1 if phase=="JIT" else 2),(owner,source,regs)
                assert "." in source and source.rsplit(".",1)[0]==owner and source not in hard_seals,(owner,source,hard_seals)
                parent=owner
                while "." in parent:
                    parent=parent.rsplit(".",1)[0]
                    assert regs[parent]["kind"]==regs[owner]["kind"] and regs[parent]["package"]==parent and regs[parent]["file"]=="__init__.py",regs
                assert (owner,site) not in real,(owner,site)
                real[(owner,site)]=(source,mode)
            if callarg(x,"ImportPackageFlowStar"):
                t=il[i-3:i];assert t[0]["Op"]=="ldnull",t
                getter=ldftn(t[1]);newobj(t[2],"PyModuleGet")
                k,keys=array_back(il,i-4)
                assert [v["Op"] for v in il[k-3:k+1]]==["ldstr","ldc.i8","ldstr","ldc.i8"],il[k-3:k+1]
                owner,site,raw,level=[v["Arg"] for v in il[k-3:k+1]]
                site=int(site);level=int(level)
                assert level==1 and getter==regs[owner]["getter"] and m["Name"]==regs[owner]["init"],(owner,m["Name"],getter,regs)
                calls.append((owner,site,raw,tuple(keys),x["Offset"]))
    wanted=[]
    for owner,raw,occ,mode,keys in expected:
        script=files[owner.replace(".","/")+"/__init__.py"];offset=site_offset(script,raw,occ)
        wanted.append((owner,offset,raw,tuple(keys),mode))
    assert real=={(owner,offset):(owner+"."+raw,mode) for owner,offset,raw,_,mode in wanted},(real,wanted)
    assert [(a,b,c,d) for a,b,c,d,_ in calls]==[(a,b,c,d) for a,b,c,d,_ in wanted],(calls,wanted)
    modes={1:"flow",2:"hidden",3:"annotation"}
    opens={tuple(r[1:3]) for r in rows if r[0]=="OPEN"}
    assert opens=={(modes[mode],owner+"."+raw) for owner,_,raw,_,mode in wanted},(opens,wanted)
    assert not [r for r in rows if r[0]=="IMPORT"],rows
    for row in rows:
        if row[0]=="RECORD":
            assert any(r[0]=="OPEN" and r[2]==row[1] and r[3]==row[3] for r in rows),(row,rows)
            assert row[2] not in {"absent"},row
    print("ACTUAL_PACKAGE_SITE_RECEIPTS",phase,real,calls,"getter",{o:regs[o]["getter"] for o,_,_,_,_ in wanted},flush=True)
    return regs,hard_seals,methods

def reject_package_receipt(data):
    for m in data["Methods"]:
        assert not any(callarg(x,"SealPackageFlowSite") or callarg(x,"ImportPackageFlowStar") for x in m["IL"]),m["Name"]
