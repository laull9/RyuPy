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

    def raw_cell(ins):
        loc=local(ins,False)
        if loc is not None:return ("loc",loc)
        code=int(ins["opcode"],16)
        if 2<=code<=5:return ("arg",code-2)
        if code in (0xe,0xfe09):return ("arg",int.from_bytes(bytes.fromhex(ins["operand_hex"]),"little"))
        raise AssertionError(ins)
    def one(qualname,layout,read_layout=None):
        sig,=[f for f,(name,src) in defined.items() if name==qualname and src==sources["plugin"]]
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
                assert captures,(label,ctx)
                j=next(j for j in range(i+2,len(seq)) if
                       (seq[j]["opcode"],seq[j].get("target",{}).get("owner"),seq[j].get("target",{}).get("name"))==
                       ("0x28","RyuPy.Runtime.PyModuleInstances","CreateOwnedFunctionWithClosureReceipt"))
                env=[]
                if layout:
                    arrays=[k for k in range(i+2,j) if seq[k]["opcode"]=="0x8d"]
                    assert arrays and integer(seq[arrays[-1]-1])==len(layout),(label,seq[i:j+1])
                    at=arrays[-1]+1
                    for k in range(len(layout)):
                        dup,index,cell,store=seq[at+4*k:at+4*k+4]
                        assert dup["opcode"]=="0x25" and integer(index)==k and store["opcode"] in ("0xa4","0xa2")
                        env.append(raw_cell(cell))
                    assert at+4*len(layout)==j,(label,seq[at:j+1])
                else:
                    assert seq[j-1]["opcode"]=="0x14",seq[j-2:j+1]
                sites.append((m["token"],delegates[d["field_token"]],ctx,captures[-1],d["field_token"],env))
        assert len(sites)==1,(label,qualname,sites)
        reads=[]
        for _,thunk,_,_,_,_ in sites:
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
        assert {(i,n) for _,i,n in reads}==set(enumerate(layout if read_layout is None else read_layout)),(label,qualname,reads)
        print("OWNED_ENV_REAL_RECEIPT",label,sources["plugin"],sig,qualname,sites,reads,flush=True)
        return sites[0]

    one("factory",[])
    middle=one("factory.<locals>.middle",["z"],[])
    leaf=one("factory.<locals>.middle.<locals>.leaf",["z","a"])
    one("ordinary",[])
    one("ordinary.<locals>.read",["__class__"])
    # middle实际core无CellGetFree读，但它构造leaf时使用自身隐藏Env[0]原始cell。
    reachable={ins["token"] for ins in methods[middle[1]]["body"]["instructions"]
               if ins["opcode"]=="0x28" and ins.get("token") in methods}
    assert leaf[0] in reachable,(leaf,reachable)
    seq=methods[leaf[0]]["body"]["instructions"]
    transfers=[]
    for i,item in enumerate(seq):
        target=item.get("target",{})
        if (item["opcode"],target.get("owner"),target.get("name"))!=("0x28","RyuPy.Runtime.PyOps","ArrayGet"):
            continue
        at=i-1
        if seq[at]["opcode"]=="0x6a":at-=1
        index=integer(seq[at])
        env_arg=raw_cell(seq[at-1])
        dest=local(seq[i+1],True)
        if dest is not None and ("loc",dest)==leaf[5][0]:
            transfers.append((leaf[0],index,env_arg,dest))
    assert len(transfers)==1 and transfers[0][1:3]==(0,("arg",1)),(transfers,leaf)
    assert leaf[5][0]!=leaf[5][1]
    print("ACTUAL_FORWARDED_UNREAD_RAW_CELL",label,middle,leaf,transfers,flush=True)
