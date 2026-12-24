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
