def verify_owned_factory(label, methods, cold, defined, integer):
    # 真正实例源码对象：编译器冷发射的 CreateCodeSource(module,file,null)。
    sources={}
    for m in methods.values():
        if not m["body"]: continue
        seq=m["body"]["instructions"]
        for i,ins in enumerate(seq):
            target=ins.get("target",{})
            if (ins["opcode"],target.get("owner"),target.get("name"))==("0x28","RyuPy.Runtime.PyTraceback","CreateCodeSource"):
                assert seq[i-3]["opcode"]=="0x72" and seq[i-2]["opcode"]=="0x72" and seq[i-1]["opcode"]=="0x14"
                assert seq[i+1]["opcode"]=="0x80"
                sources[seq[i-3]["string"]]=seq[i+1]["field_token"]
    assert set(sources)=={"plugin"},(label,sources)
    qualname="factory.<locals>.middle.<locals>.leaf" if label=="direct_deeper" else "register.<locals>.dispatch"
    sig,=[f for f,(name,src) in defined.items() if name==qualname and src==sources["plugin"]]
    delegates={}
    for m in methods.values():
        if not m["body"]: continue
        seq=m["body"]["instructions"]
        for i,ins in enumerate(seq):
            target=ins.get("target",{})
            if (ins["opcode"],target.get("owner"),target.get("name"))==("0x73","RyuPy.Runtime.PyOwnedCall",".ctor"):
                assert seq[i-2]["opcode"]=="0x14" and seq[i-1]["opcode"]=="0xfe06" and seq[i+1]["opcode"]=="0x80"
                delegates[seq[i+1]["field_token"]]=seq[i-1]["token"]
    assert delegates
    def local(ins,store):
        code=int(ins["opcode"],16)
        if (0xa<=code<=0xd if store else 0x6<=code<=0x9):
            return code-(0xa if store else 0x6)
        if code in ((0x13,0xfe0e) if store else (0x11,0xfe0c)):
            return int.from_bytes(bytes.fromhex(ins["operand_hex"]),"little")
        return None
    sites=[]
    for m in methods.values():
        if not m["body"]: continue
        seq=m["body"]["instructions"]
        for i,ins in enumerate(seq):
            if ins["opcode"]!="0x7e" or ins.get("field_token")!=sig or i+1>=len(seq):continue
            d=seq[i+1]
            if d["opcode"]!="0x7e" or d.get("field_token") not in delegates: continue
            assert seq[i-1]["opcode"]=="0x72"
            ctx=local(seq[i-2],False)
            captures=[j for j,op in enumerate(seq[:i-2]) if
                      (op["opcode"],op.get("target",{}).get("owner"),op.get("target",{}).get("name"))==
                      ("0x28","RyuPy.Runtime.PyModuleInstances","CaptureDefinitionContext")
                      and ctx is not None and local(seq[j+1],True)==ctx]
            if ctx is None:
                op=seq[i-2]
                assert (op["opcode"],op.get("target",{}).get("owner"),op.get("target",{}).get("name"))==("0x28","RyuPy.Runtime.PyModuleInstances","CaptureDefinitionContext")
                captures=[i-2]
            assert captures,(label,ctx,seq[max(0,i-12):i+3])
            j=next(j for j in range(i+2,len(seq)) if
                   (seq[j]["opcode"],seq[j].get("target",{}).get("owner"),seq[j].get("target",{}).get("name"))==
                   ("0x28","RyuPy.Runtime.PyModuleInstances","CreateOwnedFunction"))
            arrays=[k for k in range(i+2,j) if seq[k]["opcode"]=="0x8d"]
            assert arrays and integer(seq[arrays[-1]-1])==2,(label,seq[i:j+1])
            sites.append((m["token"],delegates[d["field_token"]],ctx,captures[-1],d["field_token"]))
    assert len(sites)==1,(label,sites)
    reads=[]
    for _,thunk,_,_,_ in sites:
        core_tokens={ins["token"] for ins in methods[thunk]["body"]["instructions"]
                     if ins["opcode"]=="0x28" and ins.get("token") in methods}
        for token in core_tokens:
            seq=methods[token]["body"]["instructions"]
            for at,ins in enumerate(seq):
                target=ins.get("target",{})
                if (ins["opcode"],target.get("owner"),target.get("name"))!=("0x28","RyuPy.Runtime.PyOps","CellGetFree"):continue
                assert seq[at-1]["opcode"]=="0x72"
                offset=at-2
                if seq[offset]["opcode"]=="0x6a":offset-=1
                reads.append((token,integer(seq[offset]),seq[at-1]["string"]))
    expected={(0,"z"),(1,"a")} if label=="direct_deeper" else {(0,"state"),(1,"prefix")}
    assert {(i,n) for _,i,n in reads}==expected,(label,reads)
    print("REAL_OWNED_NESTED_SIGNATURE",label,sources["plugin"],sig,qualname,sites,reads,flush=True)

