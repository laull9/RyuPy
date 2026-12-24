//! Actual ordinary class origin witness. Diagnostic only, no admission, no runtime mutation.
//! The effect contract for these primitive construction helpers is an independent obligation.
use anyhow::{bail, ensure, Result};
use ryupy_mir::{BlockId, Callee, Constant, FnId, GlobalId, GlobalStorage, LinkedProgram, LocalId, Operand, Region, RegionKind, RuntimeFn, Rvalue, Statement};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::PathBuf;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Fact { Plain, Null, ModuleName(GlobalId), Method(FnId) }

#[derive(Debug)]
struct Origin {
    owner: usize,
    function: FnId,
    block: BlockId,
    birth: usize,
    finalize: usize,
    local: LocalId,
    slot: GlobalId,
    bindings: BTreeMap<String, Fact>,
}

fn fact(op: &Operand, facts: &HashMap<LocalId,Fact>) -> Option<Fact> {
    match op {
        Operand::Const(Constant::Null) => Some(Fact::Null),
        Operand::Const(_) => Some(Fact::Plain),
        Operand::Local(l) => facts.get(l).copied(),
        Operand::Array(xs) if xs.iter().all(|x| fact(x,facts)==Some(Fact::Plain)) => Some(Fact::Plain),
        _ => None,
    }
}

fn source_owner(p: &LinkedProgram, fid: FnId) -> Option<usize> {
    let n=fid.into_raw().into_u32() as usize;
    p.source_fn_ranges.iter().position(|r| r.contains(&n))
}

fn ordinary_birth(s:&Statement)->Option<(&str,LocalId)>{
    match s {
        Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::MakeClass),args}} => match args.as_slice(){
            [Operand::Const(Constant::Str(name)),Operand::Array(bases),Operand::Const(Constant::Null)] if bases.is_empty()=>Some((name,*dest)),
            _=>None,
        },
        _=>None,
    }
}

fn prove(p:&LinkedProgram,fid:FnId,bid:BlockId,birth:usize)->Result<Origin>{
    let f=&p.functions[fid];
    let owner=source_owner(p,fid).ok_or_else(||anyhow::anyhow!("actual owner range missing"))?;
    let (mid,module)=p.modules.iter().nth(owner).ok_or_else(||anyhow::anyhow!("actual owner module missing"))?;
    ensure!(module.init==fid,"outside actual module initializer");
    ensure!(mid.into_raw().into_u32() as usize==owner,"module ordering mismatch");
    let block=&f.body.blocks[bid];
    let (name,local)=ordinary_birth(&block.stmts[birth]).ok_or_else(||anyhow::anyhow!("not actual empty-base birth"))?;
    let slot=match block.stmts.get(birth+1) {
        Some(Statement::SetGlobal{dest,value:Operand::Local(l)}) if *l==local => *dest,
        _=>bail!("no unique immediate actual publication"),
    };
    ensure!(matches!(p.globals[slot].storage,GlobalStorage::LegacyStatic),"nonlegacy actual class slot");
    ensure!(module.exports.iter().filter(|e|e.value==slot).count()==1 && module.exports.iter().any(|e|e.value==slot&&e.name==name),"class slot not exact actual owner export");
    ensure!(p.modules.iter().all(|(id,m)|id==mid||m.exports.iter().all(|e|e.value!=slot)),"cross-owner class slot");
    let module_name=module.exports.iter().find(|e|e.name=="__name__").map(|e|e.value);
    let mut slot_writes=0;let mut resets=0;let mut class_defs=0;
    for (other,g) in p.functions.iter(){
        for (bb,b) in g.body.blocks.iter(){
            for (i,s) in b.stmts.iter().enumerate(){
                if let Statement::SetGlobal{dest,value}=s {
                    if *dest==slot {
                        if other==fid&&bb==bid&&i==birth+1&&*value==Operand::Local(local){slot_writes+=1;}
                        else if other==fid&&bb==bid&&i<birth&&*value==Operand::Const(Constant::Null){resets+=1;}
                        else {bail!("class slot rewrite or extra publication");}
                    }
                }
                if other==fid&&matches!(s,Statement::Assign{dest,..} if *dest==local){class_defs+=1;}
            }
        }
    }
    ensure!(slot_writes==1&&resets<=1&&class_defs==1,"not fresh unique source class publication");
    // A source handler might observe a partially initialized class. Even
    // non-source protected intervals stay unresolved unless independently
    // approved as compiler-transparent rethrow-only, not inferred here.
    let index=bid.into_raw().into_u32() as usize;
    for r in &f.body.regions{
        let start=r.try_start.into_raw().into_u32() as usize;
        ensure!(index<start||index>=start+r.try_len,"construction in unproved EH region {r:?}");
    }
    let mut facts=HashMap::new();
    let mut initialized_modules=HashSet::new();
    let mut metadata=HashSet::new();
    let mut methods=HashSet::new();
    let mut bindings=BTreeMap::new();
    for (i,s) in block.stmts.iter().enumerate().skip(birth+2){
        match s {
            Statement::Line(_) => (),
            Statement::Assign{dest,value}=>{
                let value=match value {
                    Rvalue::Use(Operand::Global(g)) if Some(*g)==module_name && *g!=slot=>Some(Fact::ModuleName(*g)),
                    Rvalue::Use(op)=>match fact(op,&facts) {
                        v @ Some(Fact::Plain|Fact::ModuleName(_)|Fact::Null)=>v,
                        _=>None,
                    },
                    Rvalue::Box{value,..} if fact(value,&facts)==Some(Fact::Plain)=>Some(Fact::Plain),
                    Rvalue::MakeFunction{instance_context:None,func,env,defaults} if env.is_empty()&&source_owner(p,*func)==Some(owner)=>{
                        let method=&p.functions[*func];
                        ensure!(method.env.is_none()&&method.module_state.is_none()&&method.definition.is_some(),"method source state unknown");
                        ensure!(method.param_meta.len()==defaults.len(),"actual default slot count");
                        for (meta,value) in method.param_meta.iter().zip(defaults){
                            ensure!(if meta.has_default{fact(value,&facts)==Some(Fact::Plain)}else{*value==Operand::Const(Constant::Null)},"actual method default slot mismatch");
                        }
                        ensure!(methods.insert(*func),"duplicate method object construction");
                        Some(Fact::Method(*func))
                    }
                    _=>None,
                }.ok_or_else(||anyhow::anyhow!("unknown construction computation {s:?}"))?;
                ensure!(facts.insert(*dest,value).is_none(),"construction local reassigned");
            }
            Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FunctionModule),args})=>{
                let [value,module]=args.as_slice() else{bail!("actual module metadata ABI")};
                let Some(Fact::Method(m))=fact(value,&facts) else{bail!("function module target is not fresh method")};
                ensure!(matches!(fact(module,&facts),Some(Fact::ModuleName(g)) if Some(g)==module_name)&&initialized_modules.insert(m),"unproved owner module binding");
            }
            Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FunctionMetadata),args})=>{
                let [value,doc,keys,values]=args.as_slice() else{bail!("actual function metadata ABI")};
                let Some(Fact::Method(m))=fact(value,&facts) else{bail!("metadata target not fresh method")};
                ensure!(matches!(fact(doc,&facts),Some(Fact::Plain|Fact::Null))&&fact(keys,&facts)==Some(Fact::Plain)&&fact(values,&facts)==Some(Fact::Plain)&&metadata.insert(m),"unproved function metadata");
            }
            Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args})=>{
                let [Operand::Local(receiver),Operand::Const(Constant::Str(key)),value]=args.as_slice() else{bail!("nonliteral or aliased class attribute")};
                ensure!(*receiver==local,"class receiver not actual fresh object");
                ensure!(!key.starts_with("__")||matches!(key.as_str(),"__doc__"|"__init__"),"unproved special hook {key}");
                let v=fact(value,&facts).ok_or_else(||anyhow::anyhow!("unproved class attribute value"))?;
                match v {
                    Fact::Plain=>ensure!(key!="__init__","init not actual source function"),
                    Fact::Method(m)=>{
                        ensure!(key!="__doc__"&&initialized_modules.contains(&m),"class method lacks actual owner metadata binding");
                        let def=p.functions[m].definition.as_ref().unwrap();
                        ensure!(def.lexical_qualname==format!("{name}.{key}"),"actual method source provenance differs");
                    }
                    _=>bail!("class field leaks nonplain authority"),
                }
                ensure!(bindings.insert(key.clone(),v).is_none(),"class attribute written twice");
            }
            Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args})=>{
                ensure!(args.as_slice()==[Operand::Local(local)],"finalize receiver differs from actual origin");
                ensure!(bindings.values().filter(|x|matches!(x,Fact::Method(_))).count()==methods.len(),"created method escapes actual class bindings");
                ensure!(bindings.values().any(|x|matches!(x,Fact::Method(_))),"no actual ordinary method binding");
                return Ok(Origin{owner,function:fid,block:bid,birth,finalize:i,local,slot,bindings});
            }
            _=>bail!("unknown statement while class incomplete {s:?}")
        }
    }
    bail!("actual ordinary finalize absent")
}

#[test]
fn actual_ordinary_class_origin_witness(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT")else{return};
    let root=PathBuf::from(root);
    let mut admitted=0;
    for pkg in ["tomli","texttable","docopt"]{
        let case=root.join("cases").join(pkg);
        let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut s=crate::Session::default();
        let (mut p,_,_)=crate::compile_linked_locations(&mut s,&entry,&[],true,None,true).unwrap();
        ryupy_mir::source_provenance::require_linked(&p).unwrap();
        let mut sites=Vec::new();
        for (fid,f) in p.functions.iter(){
            for (bid,b) in f.body.blocks.iter(){
                for (pos,st) in b.stmts.iter().enumerate(){
                    if let Some((name,_))=ordinary_birth(st){sites.push((fid,bid,pos,name.to_owned()));}
                }
            }
        }
        for (fid,bid,birth,label) in sites {
            match prove(&p,fid,bid,birth) {
                Err(e)=>println!("ACTUAL_CLASS_ORIGIN_REFUSAL {pkg} {label}: {e:#}; exports={:?}; regions={:?}",p.modules.iter().nth(source_owner(&p,fid).unwrap()).unwrap().1.exports,p.functions[fid].body.regions),
                Ok(origin)=>{
                    println!("ACTUAL_CLASS_ORIGIN_STRUCTURAL {pkg} {label} {origin:?} effect_contract_proven=false class_instance_authority=false");
                    admitted+=1;
                    assert_eq!(origin.owner,source_owner(&p,origin.function).unwrap());
                    assert_eq!(origin.block,bid);assert_eq!(origin.birth,birth);
                    // Mutants operate on actual linked origin; never execute mutant.
                    let at=origin.finalize;
                    let saved=p.functions[fid].body.blocks[bid].stmts[at].clone();
                    p.functions[fid].body.blocks[bid].stmts[at]=Statement::Line(1);
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.blocks[bid].stmts[at]=saved;
                    let dup=Statement::SetGlobal{dest:origin.slot,value:Operand::Local(origin.local)};
                    p.functions[fid].body.blocks[bid].stmts.insert(at+1,dup);
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.blocks[bid].stmts.remove(at+1);
                    let pos=(birth+2..at).find(|i|matches!(&p.functions[fid].body.blocks[bid].stmts[*i],Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),..}))).unwrap();
                    let saved=p.functions[fid].body.blocks[bid].stmts[pos].clone();
                    if let Statement::Eval(Rvalue::Call{args,..})=&mut p.functions[fid].body.blocks[bid].stmts[pos]{args[1]=Operand::Global(origin.slot);}
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.blocks[bid].stmts[pos]=saved.clone();
                    if let Statement::Eval(Rvalue::Call{args,..})=&mut p.functions[fid].body.blocks[bid].stmts[pos]{args[2]=Operand::Local(origin.local);}
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.blocks[bid].stmts[pos]=saved.clone();
                    p.functions[fid].body.blocks[bid].stmts[pos]=Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::WriteObject),args:vec![Operand::Local(origin.local)]});
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.blocks[bid].stmts[pos]=saved;
                    let mp=(birth+2..at).find(|i|matches!(&p.functions[fid].body.blocks[bid].stmts[*i],Statement::Assign{value:Rvalue::MakeFunction{..},..})).unwrap();
                    let other=p.functions.iter().find_map(|(f,_)|(source_owner(&p,f)!=Some(origin.owner)).then_some(f)).unwrap();
                    let saved=p.functions[fid].body.blocks[bid].stmts[mp].clone();
                    if let Statement::Assign{value:Rvalue::MakeFunction{func,..},..}=&mut p.functions[fid].body.blocks[bid].stmts[mp]{*func=other;}
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.blocks[bid].stmts[mp]=saved;
                    let handler=p.functions[fid].body.blocks.iter().find_map(|(id,_)|(id!=bid).then_some(id)).unwrap_or(bid);
                    p.functions[fid].body.regions.push(Region{source_handler_chain:None,kind:RegionKind::CatchAll,try_start:bid,try_len:1,handler,exc_local:None});
                    assert!(prove(&p,fid,bid,birth).is_err());p.functions[fid].body.regions.pop();
                    let (owner_id,owner_mod)=p.modules.iter().nth(origin.owner).unwrap();
                    let duplicate=owner_mod.exports.iter().find(|e|e.value==origin.slot).unwrap().clone();
                    let another=p.modules.iter().find_map(|(id,_)|(id!=owner_id).then_some(id)).unwrap();
                    p.modules[another].exports.push(duplicate);
                    assert!(prove(&p,fid,bid,birth).is_err());p.modules[another].exports.pop();
                    prove(&p,fid,bid,birth).unwrap();
                    println!("ACTUAL_CLASS_ORIGIN_MUTATIONS_REJECTED {pkg} {label} count=8");
                }
            }
        }
    }
    assert!(admitted>=2,"actual ordinary construct proof remained too narrow; raw refusals preserved");
}

#[derive(Debug)]
struct ReceiverFacts { aliases: HashSet<LocalId>, writes: BTreeMap<String,usize>, reads:BTreeMap<String,usize>, calls:BTreeMap<String,usize> }

fn operand_has(o:&Operand, aliases:&HashSet<LocalId>)->bool{
    match o {
        Operand::Local(l)=>aliases.contains(l),
        Operand::Array(xs)=>xs.iter().any(|x|operand_has(x,aliases)),
        _=>false,
    }
}
fn rhs_inputs(r:&Rvalue)->Option<Vec<&Operand>>{
    Some(match r{
        Rvalue::Use(o)|Rvalue::Box{value:o,..}|Rvalue::Unbox{value:o,..}|Rvalue::DynTruthy{value:o}|Rvalue::IsBoxedF64{value:o}|Rvalue::IsBoxedI64{value:o}|Rvalue::UnboxExactF64{value:o}|Rvalue::UnboxExactI64{value:o}=>vec![o],
        Rvalue::Binary{lhs,rhs,..}|Rvalue::DynBinary{lhs,rhs,..}|Rvalue::DynCompare{lhs,rhs,..}=>vec![lhs,rhs],
        Rvalue::Unary{operand,..}|Rvalue::DynUnary{operand,..}|Rvalue::Cast{operand,..}=>vec![operand],
        Rvalue::Call{args,..}|Rvalue::NewObject{args,..}=>args.iter().collect(),
        Rvalue::CallWithArgs{prefix,args,..}=>prefix.iter().chain(args).collect(),
        Rvalue::DynCallValue{callee,args}=>std::iter::once(callee).chain(args).collect(),
        Rvalue::DynCallMethod{captured,obj,args,..}=>captured.iter().chain(std::iter::once(obj)).chain(args).collect(),
        Rvalue::GetField{obj,..}=>vec![obj],
        Rvalue::CatchException|Rvalue::IsVector128Supported=>vec![],
        _=>return None,
    })
}
fn method_assignments(f:&ryupy_mir::Function)->HashMap<LocalId,Vec<&Rvalue>>{
    let mut defs=HashMap::<_,Vec<_>>::new();
    for (_,b) in f.body.blocks.iter(){for s in &b.stmts{if let Statement::Assign{dest,value}=s{defs.entry(*dest).or_default().push(value);}}}
    defs
}
fn receiver_aliases(f:&ryupy_mir::Function)->Result<HashSet<LocalId>>{
    let self_id=*f.params.first().ok_or_else(||anyhow::anyhow!("ordinary method has no receiver param"))?;
    let defs=method_assignments(f);
    ensure!(!defs.contains_key(&self_id),"receiver parameter reassigned");
    let mut aliases=HashSet::from([self_id]);
    loop{
        let before=aliases.len();
        for (dest,values) in &defs {
            if values.iter().any(|r|matches!(r,Rvalue::Use(o) if operand_has(o,&aliases))){
                ensure!(values.len()==1&&matches!(values[0],Rvalue::Use(Operand::Local(l)) if aliases.contains(l)),"receiver alias merge or reassignment");
                aliases.insert(*dest);
            }
        }
        if aliases.len()==before{return Ok(aliases);}
    }
}
fn plain_data(o:&Operand,defs:&HashMap<LocalId,Vec<&Rvalue>>,params:&HashSet<LocalId>,seen:&mut HashSet<LocalId>)->bool{
    match o{
        Operand::Const(Constant::Null)=>false,
        Operand::Const(_)=>true,
        Operand::Array(xs)=>xs.iter().all(|x|plain_data(x,defs,params,seen)),
        Operand::Local(l)=>{
            if params.contains(l)&&!defs.contains_key(l){return true;}
            if !seen.insert(*l){return false;}
            let yes=match defs.get(l).map(Vec::as_slice){
                Some([Rvalue::Use(o)|Rvalue::Box{value:o,..}])=>plain_data(o,defs,params,seen),
                Some([Rvalue::Call{callee:Callee::Runtime(RuntimeFn::MakeDict|RuntimeFn::MakeSet|RuntimeFn::MakeList|RuntimeFn::MakeTuple),args}])=>args.iter().all(|o|plain_data(o,defs,params,seen)),
                Some([Rvalue::CallWithArgs{callee:RuntimeFn::MakeDict|RuntimeFn::MakeSet|RuntimeFn::MakeList|RuntimeFn::MakeTuple,prefix,args}])=>prefix.iter().chain(args).all(|o|plain_data(o,defs,params,seen)),
                Some([Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}])=>matches!(args.first(),Some(Operand::Const(Constant::Str(n))) if matches!(n.as_str(),"dict"|"set"|"list"|"tuple"))&&args.iter().skip(1).all(|o|plain_data(o,defs,params,seen)),
                Some([Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynNone),args}])=>args.is_empty(),
                _=>false,
            };
            seen.remove(l);yes
        }
        _=>false,
    }
}
fn actual_field_writes(p:&LinkedProgram,origin:&Origin)->Result<BTreeMap<String,usize>>{
    let mut fields=BTreeMap::new();
    for v in origin.bindings.values(){
        let Fact::Method(m)=v else{continue};
        let f=&p.functions[*m];let aliases=receiver_aliases(f)?;let defs=method_assignments(f);
        let args=f.params.iter().skip(1).copied().collect::<HashSet<_>>();
        for (_,b) in f.body.blocks.iter(){for s in &b.stmts{
            if let Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args:a})|Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args:a},..}=s {
                if a.first().is_some_and(|o|operand_has(o,&aliases)){
                    let [Operand::Local(receiver),Operand::Const(Constant::Str(key)),value]=a.as_slice() else{bail!("unproved receiver field write")};
                    ensure!(aliases.contains(receiver)&&!key.starts_with("__")&&!origin.bindings.contains_key(key),"descriptor or metadata receiver field write");
                    ensure!(plain_data(value,&defs,&args,&mut HashSet::new()),"receiver field write value not proven conditionally deep data {key}: {value:?}");
                    *fields.entry(key.clone()).or_default()+=1;
                }
            }
        }}
    }
    ensure!(!fields.is_empty(),"no actual field writes");
    Ok(fields)
}
fn method_receiver_witness(p:&LinkedProgram,origin:&Origin,m:FnId,fields:&BTreeMap<String,usize>)->Result<ReceiverFacts>{
    let f=&p.functions[m];let aliases=receiver_aliases(f)?;
    let mut out=ReceiverFacts{aliases:aliases.clone(),writes:BTreeMap::new(),reads:BTreeMap::new(),calls:BTreeMap::new()};
    let mut captures=HashMap::<LocalId,(LocalId,String,BlockId,usize)>::new();
    let mut flags=HashMap::<LocalId,(LocalId,BlockId,usize)>::new();
    let defs=method_assignments(f);
    for (bid,b) in f.body.blocks.iter(){for (pos,s) in b.stmts.iter().enumerate(){
        if let Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CaptureModuleTarget),args}}=s{
            if args.first().is_some_and(|o|operand_has(o,&aliases)){
                let [Operand::Local(l),Operand::Const(Constant::Str(key))]=args.as_slice() else{bail!("unknown capture receiver")};
                ensure!(aliases.contains(l)&&matches!(origin.bindings.get(key),Some(Fact::Method(_)))&&defs.get(dest).is_some_and(|x|x.len()==1),"capture actual method identity unknown");
                captures.insert(*dest,(*l,key.clone(),bid,pos));
            }
        }
        if let Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::IsModule),args}}=s{
            if args.first().is_some_and(|o|operand_has(o,&aliases)){
                let [Operand::Local(l)]=args.as_slice()else{bail!("unknown flag receiver")};
                ensure!(aliases.contains(l)&&defs.get(dest).is_some_and(|x|x.len()==1),"flag identity unknown");
                flags.insert(*dest,(*l,bid,pos));
            }
        }
    }}
    let capture_ids=captures.keys().chain(flags.keys()).copied().collect::<HashSet<_>>();
    let mut consumed=HashSet::new();
    let mut consume=|flag:&Operand,target:&Operand,key:&str,bid:BlockId,pos:usize|->Result<()>{
        let (Operand::Local(flag),Operand::Local(target))=(flag,target)else{bail!("actual capture/flag local identity absent")};
        let Some((frecv,fb,fp))=flags.get(flag)else{bail!("actual flag provenance absent")};
        let Some((trecv,tk,tb,tp))=captures.get(target)else{bail!("actual target provenance absent")};
        ensure!(frecv==trecv&&*fb==bid&&*tb==bid&&*fp<*tp&&*tp<pos&&tk==key,"capture/flag not pair of same actual receiver/source order");
        ensure!(consumed.insert(*flag)&&consumed.insert(*target),"capture or flag consumed twice");
        Ok(())
    };
    for (bid,b) in f.body.blocks.iter(){
        for (pos,s) in b.stmts.iter().enumerate(){
            let r=match s{
                Statement::Assign{value,..}|Statement::Eval(value)=>value,
                Statement::SetGlobal{value,..}=>{ensure!(!operand_has(value,&aliases)&&!operand_has(value,&capture_ids),"receiver or bound capture published");continue;},
                Statement::SetField{obj,value,..}=>{ensure!(!operand_has(obj,&aliases)&&!operand_has(value,&aliases)&&!operand_has(obj,&capture_ids)&&!operand_has(value,&capture_ids),"receiver escapes through field operation");continue;},
                Statement::Line(_)=>continue,
            };
            let inputs=rhs_inputs(r).ok_or_else(||anyhow::anyhow!("unclassified receiver operand form {r:?}"))?;
            let recv=inputs.iter().any(|o|operand_has(o,&aliases));
            let cap=inputs.iter().any(|o|operand_has(o,&capture_ids));
            if !recv&&!cap{continue;}
            match r{
                Rvalue::Use(Operand::Local(l)) if aliases.contains(l)&&!cap=>(),
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr|RuntimeFn::DynGetAttr),args}=>{
                    let Some(Operand::Local(l))=args.first()else{bail!("not direct actual receiver")};
                    let Some(Operand::Const(Constant::Str(key)))=args.get(1)else{bail!("nonliteral instance attribute")};
                    ensure!(aliases.contains(l)&&!key.starts_with("__")&&!cap,"runtime receiver metadata or capture escape");
                    let write=matches!(r,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),..});
                    if write{
                        ensure!(fields.contains_key(key)&&args.len()==3&&!operand_has(&args[2],&aliases),"unknown receiver write");
                        *out.writes.entry(key.clone()).or_default()+=1;
                    }else{
                        ensure!(args.len()==2&&(fields.contains_key(key)||origin.bindings.get(key)==Some(&Fact::Plain)),"unknown instance data/descriptor field {key}");
                        *out.reads.entry(key.clone()).or_default()+=1;
                    }
                }
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::IsModule),args}=>{
                    ensure!(matches!(args.as_slice(),[Operand::Local(l)] if aliases.contains(l))&&!cap,"unproved receiver capture discriminator");
                }
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CaptureModuleTarget),args}=>{
                    ensure!(matches!(args.as_slice(),[Operand::Local(l),Operand::Const(Constant::Str(key))] if aliases.contains(l)&&matches!(origin.bindings.get(key),Some(Fact::Method(_))))&&!cap,"unproved source capture");
                }
                Rvalue::DynCallMethod{captured,obj,name,args}=>{
                    ensure!(matches!(origin.bindings.get(name),Some(Fact::Method(_)))&&args.iter().all(|o|!operand_has(o,&aliases)&&!operand_has(o,&capture_ids)),"unproved bound source invocation {r:?}");
                    match captured{
                        Some(flag)=>consume(flag,obj,name,bid,pos)?,
                        None=>ensure!(matches!(obj,Operand::Local(l) if aliases.contains(l))&&!cap,"direct bound receiver not actual original instance"),
                    }
                    *out.calls.entry(name.clone()).or_default()+=1;
                }
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CallCapturedMethod),args}=>{
                    let [flag,target,Operand::Const(Constant::Str(name)),Operand::Array(actual),Operand::Array(keys),Operand::Array(values)]=args.as_slice() else {bail!("actual array capture ABI mismatch")};
                    ensure!(matches!(origin.bindings.get(name),Some(Fact::Method(_)))&&keys.len()==values.len()&&keys.iter().all(|k|matches!(k,Operand::Const(Constant::Str(_))))&&actual.iter().chain(values).all(|o|!operand_has(o,&aliases)&&!operand_has(o,&capture_ids)),"capture escaped into nonbound arguments");
                    consume(flag,target,name,bid,pos)?;
                    *out.calls.entry(name.clone()).or_default()+=1;
                }
                _=>bail!("receiver or captured target escapes through {r:?}")
            }
        }
        let used=match &b.terminator{
            ryupy_mir::Terminator::Return(v)=>v.iter().collect::<Vec<_>>(),
            ryupy_mir::Terminator::Branch{cond,..}=>vec![cond],
            ryupy_mir::Terminator::Raise{value,cause}=>value.iter().chain(cause).collect(),
            ryupy_mir::Terminator::Suspend{..}=>bail!("receiver generator unknown"),
            _=>vec![],
        };
        ensure!(used.iter().all(|o|!operand_has(o,&aliases)&&!operand_has(o,&capture_ids)),"receiver escapes return/branch/raise");
    }
    ensure!(consumed==capture_ids,"capture/flag were not uniquely consumed by actual source bound calls");
    Ok(out)
}
fn class_constructor_sites(p:&LinkedProgram,origin:&Origin)-> Vec<(FnId,BlockId,usize)>{
    let mut sites=Vec::new();
    let class_name=&p.modules.iter().nth(origin.owner).unwrap().1.exports.iter().find(|e|e.value==origin.slot).unwrap().name;
    for (fid,f) in p.functions.iter(){
        for (bid,b) in f.body.blocks.iter(){
            let mut cls=HashSet::new();
            for (i,s) in b.stmts.iter().enumerate(){
                let (dest,r)=match s{
                    Statement::Assign{dest,value}=>(Some(*dest),value),
                    Statement::Eval(value)=>(None,value),_=>continue,
                };
                let selected=|o:&Operand|matches!(o,Operand::Global(g) if *g==origin.slot)||matches!(o,Operand::Local(l) if cls.contains(l));
                if matches!(r,Rvalue::DynCallValue{callee,args} if selected(callee)&&args.is_empty()){
                    sites.push((fid,bid,i));
                }
                if let Some(d)=dest {
                    if matches!(r,Rvalue::Use(o) if selected(o))||matches!(r,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::LoadName),args} if matches!(args.as_slice(),[Operand::Global(g),Operand::Const(Constant::Str(n))] if *g==origin.slot&&n==class_name)){
                        cls.insert(d);
                    }else{cls.remove(&d);}
                }
            }
        }
    }
    sites
}

#[test]
fn actual_conditional_ordinary_receiver_field_witness(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT")else{return};
    let root=PathBuf::from(root);let pkg="tomli";let case=root.join("cases").join(pkg);
    let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
    let mut s=crate::Session::default();let (mut p,_,_)=crate::compile_linked_locations(&mut s,&entry,&[],true,None,true).unwrap();
    ryupy_mir::source_provenance::require_linked(&p).unwrap();
    let mut classes=Vec::new();
    for (fid,f) in p.functions.iter(){for (bid,b) in f.body.blocks.iter(){for (i,st) in b.stmts.iter().enumerate(){
        if let Some((name,_))=ordinary_birth(st){if let Ok(o)=prove(&p,fid,bid,i){classes.push((name.to_owned(),o));}}
    }}}
    let mut passed=0;
    for (name,o) in classes{
        let sites=class_constructor_sites(&p,&o);
        println!("ACTUAL_CONDITIONAL_CLASS_CONSTRUCTOR {name} {sites:?} actual_method_dispatch_not_certified=true");
        let fields=match actual_field_writes(&p,&o){Ok(f)=>f,Err(e)=>{println!("ACTUAL_FIELD_CONDITION_REFUSAL {name}: {e:#}");continue;}};
        println!("ACTUAL_CONDITIONAL_DEEP_FIELD_WRITES {name} {fields:?} conditional_plain_args=true");
        let mut failures=0;
        for v in o.bindings.values(){if let Fact::Method(m)=v{
            match method_receiver_witness(&p,&o,*m,&fields){
                Ok(w)=>{println!("ACTUAL_CONDITIONAL_RECEIVER {name} method={m:?} aliases={:?} writes={:?} reads={:?} calls={:?}",w.aliases,w.writes,w.reads,w.calls);}
                Err(e)=>{println!("ACTUAL_CONDITIONAL_RECEIVER_REFUSAL {name} method={m:?} {e:#}");failures+=1;}
            }
        }}
        if sites.is_empty()||failures!=0{continue;}
        let init=match o.bindings.get("__init__"){Some(Fact::Method(f))=>*f,_=>continue};
        let self_id=p.functions[init].params[0];
        let (bb,pos)=p.functions[init].body.blocks.iter().find_map(|(id,b)|b.stmts.iter().enumerate().find_map(|(i,s)|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),..})).then_some((id,i)))).unwrap();
        let saved=p.functions[init].body.blocks[bb].stmts[pos].clone();
        if let Statement::Eval(Rvalue::Call{args,..})=&mut p.functions[init].body.blocks[bb].stmts[pos]{args[2]=Operand::Local(self_id);}
        assert!(actual_field_writes(&p,&o).is_err());p.functions[init].body.blocks[bb].stmts[pos]=saved.clone();
        let module_slot=p.functions.iter().find_map(|(_,f)|{
            f.body.blocks.iter().find_map(|(_,b)|{
                b.stmts.iter().enumerate().find_map(|(idx,st)|match st{
                    Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportModule),..}}=>b.stmts.iter().skip(idx+1).find_map(|s|match s{Statement::SetGlobal{dest:g,value:Operand::Local(l)} if l==dest=>Some(*g),_=>None}),
                    _=>None,
                })
            })
        }).expect("actual linked native module publication");
        if let Statement::Eval(Rvalue::Call{args,..})=&mut p.functions[init].body.blocks[bb].stmts[pos]{args[2]=Operand::Global(module_slot);}
        assert!(actual_field_writes(&p,&o).is_err());p.functions[init].body.blocks[bb].stmts[pos]=saved.clone();
        if let Statement::Eval(Rvalue::Call{args,..})=&mut p.functions[init].body.blocks[bb].stmts[pos]{args[1]=Operand::Const(Constant::Str("__dict__".into()));}
        assert!(actual_field_writes(&p,&o).is_err());p.functions[init].body.blocks[bb].stmts[pos]=saved.clone();
        if let Statement::Eval(Rvalue::Call{args,..})=&mut p.functions[init].body.blocks[bb].stmts[pos]{args[1]=Operand::Const(Constant::Str("__init__".into()));}
        assert!(actual_field_writes(&p,&o).is_err());p.functions[init].body.blocks[bb].stmts[pos]=saved.clone();
        let field_value=match &saved{Statement::Eval(Rvalue::Call{args,..})=>args[2].clone(),_=>unreachable!()};
        if let Operand::Local(l)=field_value{
            let previous=(0..pos).find(|i|matches!(&p.functions[init].body.blocks[bb].stmts[*i],Statement::Assign{dest,..} if *dest==l)).unwrap();
            let original=p.functions[init].body.blocks[bb].stmts[previous].clone();
            p.functions[init].body.blocks[bb].stmts[previous]=Statement::Assign{dest:l,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::MakeList),args:vec![Operand::Local(self_id)]}};
            assert!(actual_field_writes(&p,&o).is_err());p.functions[init].body.blocks[bb].stmts[previous]=original;
        }else{panic!("actual constructor field source not local");}
        p.functions[init].body.blocks[bb].stmts[pos]=saved;
        let original_term=p.functions[init].body.blocks[bb].terminator.clone();
        p.functions[init].body.blocks[bb].terminator=ryupy_mir::Terminator::Return(Some(Operand::Local(self_id)));
        assert!(method_receiver_witness(&p,&o,init,&fields).is_err());p.functions[init].body.blocks[bb].terminator=original_term;
        p.functions[init].body.blocks[bb].stmts.insert(pos,Statement::Assign{dest:self_id,value:Rvalue::Use(Operand::Const(Constant::None))});
        assert!(method_receiver_witness(&p,&o,init,&fields).is_err());p.functions[init].body.blocks[bb].stmts.remove(pos);
        // The actual class-bound source call has two provenance tokens, not
        // the raw receiver. Cross-check a changed flag and changed method key.
        let mut bound=None;
        for v in o.bindings.values(){
            let Fact::Method(m)=v else{continue};
            let ff=&p.functions[*m];let alias=receiver_aliases(ff).unwrap();
            for (bid,b) in ff.body.blocks.iter(){
                let target_locals=b.stmts.iter().filter_map(|s|match s{
                    Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CaptureModuleTarget),args}} if args.first().is_some_and(|x|operand_has(x,&alias))=>Some(*dest),
                    _=>None,
                }).collect::<HashSet<_>>();
                for (i,s) in b.stmts.iter().enumerate(){
                    let r=match s{Statement::Assign{value,..}|Statement::Eval(value)=>value,_=>continue};
                    let target=match r{
                        Rvalue::DynCallMethod{captured:Some(_),obj,..}=>Some(obj),
                        Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CallCapturedMethod),args}=>args.get(1),
                        _=>None,
                    };
                    if matches!(target,Some(Operand::Local(l)) if target_locals.contains(l)){bound=Some((*m,bid,i));break;}
                }
            }
        }
        let (bm,bb,bi)=bound.expect("actual source bound call site");
        let saved=p.functions[bm].body.blocks[bb].stmts[bi].clone();
        let val=match &mut p.functions[bm].body.blocks[bb].stmts[bi]{Statement::Assign{value,..}|Statement::Eval(value)=>value,_=>unreachable!()};
        match val{
            Rvalue::DynCallMethod{captured,obj,..}=>*captured=Some(obj.clone()),
            Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CallCapturedMethod),args}=>args[0]=args[1].clone(),
            _=>unreachable!(),
        }
        assert!(method_receiver_witness(&p,&o,bm,&fields).is_err());p.functions[bm].body.blocks[bb].stmts[bi]=saved.clone();
        let val=match &mut p.functions[bm].body.blocks[bb].stmts[bi]{Statement::Assign{value,..}|Statement::Eval(value)=>value,_=>unreachable!()};
        match val{
            Rvalue::DynCallMethod{name,..}=>*name="__dict__".into(),
            Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CallCapturedMethod),args}=>args[2]=Operand::Const(Constant::Str("__dict__".into())),
            _=>unreachable!(),
        }
        assert!(method_receiver_witness(&p,&o,bm,&fields).is_err());p.functions[bm].body.blocks[bb].stmts[bi]=saved;
        assert_eq!(actual_field_writes(&p,&o).unwrap(),fields);method_receiver_witness(&p,&o,init,&fields).unwrap();method_receiver_witness(&p,&o,bm,&fields).unwrap();
        println!("ACTUAL_CONDITIONAL_RECEIVER_MUTATIONS_REJECTED {name} count=9");
        passed+=1;
    }
    assert!(passed>=1,"no actual complete conditional class receiver witness");
}

mod closure_diagnostic { include!("class_capability_diagnostic.rs"); }
