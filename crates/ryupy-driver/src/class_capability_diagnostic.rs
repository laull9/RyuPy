// Development-only actual package dependency plan, no admission or registration change.
// Exact resolved source owners, package parents and actual linked import/export sites.
// Unknown/absent and general callable/authority effects are explicitly unresolved.
use crate::modules::{self, SourceKind, SourceModule};
use anyhow::{Result, ensure};
use ryupy_mir::{Callee, Constant, GlobalId, GlobalStorage, LinkedProgram, ModuleExecutionKind, ModuleLocation, Operand, RuntimeFn, Rvalue, Statement};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Registrar {
    Core, Math, RegexTextWrap, Collections, Types, Functools, ContextTyping,
    Future, DateTime, String, Warnings, Os,
}
// Real whole registrar groups (not API-member or business-package specialization).
// This map is discovery only until actual registrar provenance/census/effects are proven.
fn registrar(name: &str) -> Option<Registrar> {
    Some(match name {
        "sys" | "builtins" => Registrar::Core,
        "math" => Registrar::Math,
        "re" | "textwrap" => Registrar::RegexTextWrap,
        "collections" | "collections.abc" => Registrar::Collections,
        "types" => Registrar::Types,
        "functools" => Registrar::Functools,
        "contextlib" | "typing" => Registrar::ContextTyping,
        "__future__" => Registrar::Future,
        "datetime" => Registrar::DateTime,
        "string" => Registrar::String,
        "warnings" => Registrar::Warnings,
        "os" | "os.path" => Registrar::Os,
        _ => return None,
    })
}
#[derive(Debug, Clone, PartialEq, Eq)]
enum Target {
    HardOwner(usize),
    NativeCandidate(Registrar),
    // Not absence authority: compiler lexical census misses dynamic registration.
    Unknown(String),
}
#[derive(Debug)]
struct Owner {
    id: usize,
    name: String,
    parent: Option<usize>,
    source_sha256: String,
    logical: String,
    init: u32,
    function_range: std::ops::Range<usize>,
}
#[derive(Debug)]
struct Site {
    owner: usize,
    function: u32,
    block: u32,
    statement: usize,
    module: String,
    member: Option<String>,
    target: Target,
    // A real export slot is not a value/identity proof. Keep possible child separately.
    export_slot: Option<GlobalId>,
    attribute_child: Option<Target>,
    parents: Vec<(String, Target)>,
    regions: Vec<String>,
    publication_slots: Vec<GlobalId>,
}
#[derive(Debug)]
struct Analysis {
    owners: Vec<Owner>,
    warm_pairs: Vec<(u32,u32)>,
    sites: Vec<Site>,
    candidate_roots: BTreeSet<Registrar>,
    unresolved: BTreeSet<String>,
    // Diagnostic only: no RuntimeFn granted as a semantic authority equivalence.
    effects: BTreeMap<String,usize>,
}
fn module_name_ok(name: &str) -> bool {
    !name.is_empty() && name.split('.').all(|p| !p.is_empty() && p.bytes().enumerate().all(|(i,b)| if i==0 { b.is_ascii_alphabetic() || b==b'_' } else { b.is_ascii_alphanumeric() || b==b'_' }))
}
fn absolute(path: PathBuf, cwd: &Path) -> PathBuf { if path.is_absolute() {path} else {cwd.join(path)} }
fn analyze(sources: &[SourceModule], entry: usize, roots: &[PathBuf], p: &LinkedProgram) -> Result<Analysis> {
    ensure!(entry==0 && p.entry.into_raw().into_u32()==0 && roots.len()==1 && (2..=256).contains(&sources.len()), "package graph root or budget");
    ensure!(p.modules.len()==sources.len() && p.source_fn_ranges.len()==sources.len()
        && p.external_provider.is_none() && p.candidate_modules.is_empty() && p.optional_sources.is_none()
        && p.metadata_unavailable.is_none() && p.native_locales.is_none() && p.distribution_metadata.is_none()
        && p.trace_product.is_none() && p.native_modules.interfaces.is_none() && !p.native_modules.inspect,
        "package graph actual resolver or runtime scope unknown");
    ensure!(p.hard_named_sources.is_empty() && p.ordered_parent_read.is_none(), "package graph named/ordered authority unknown");
    ryupy_mir::source_provenance::require_linked(p).map_err(|e| anyhow::anyhow!(e.join("; ")))?;
    let cwd=std::env::current_dir()?;
    let mut by_name=BTreeMap::new();
    let mut owners=Vec::new();
    let mut export_owner=HashMap::<GlobalId,usize>::new();
    let mut export_names=Vec::<BTreeMap<String,GlobalId>>::new();
    let mut next=0;
    for (i,((mid,m),s)) in p.modules.iter().zip(sources).enumerate() {
        let range=&p.source_fn_ranges[i];
        ensure!(mid.into_raw().into_u32() as usize==i && s.hard && !s.candidate && s.catalog.is_none()
            && s.resource_discovery.is_none() && s.parse_diagnostics.is_empty() && module_name_ok(&s.name)
            && m.name==s.name && m.package==s.package && m.file==s.file && m.is_package==(s.kind==SourceKind::Package)
            && m.execution==ModuleExecutionKind::LegacySingleton && m.location==ModuleLocation::LegacyDiagnostic
            && s.logical_source==modules::logical_source(&s.name,&s.file,s.kind)
            && range.start==next && range.contains(&(m.init.into_raw().into_u32() as usize)),
            "package actual source/owner identity: {}", s.name);
        if i==entry { ensure!(s.kind==SourceKind::Entry && s.name=="__main__" && s.package.is_empty(),"actual entry"); }
        else {
            ensure!(s.kind!=SourceKind::Entry && !crate::source_probe::runtime_registered_name(&s.name)
                && modules::resolve_in(roots,&s.name).is_some_and(|(path,kind)| absolute(path,&cwd)==s.resolved_source_path && kind==s.kind),
                "hard source shadow or resolution mismatch: {}",s.name);
            let want_package=if s.kind==SourceKind::Package {s.name.as_str()} else {s.name.rsplit_once('.').map_or("",|(a,_)|a)};
            ensure!(s.package==want_package,"declared package context mismatch");
        }
        let origin=ryupy_mir::source_provenance::for_function(&p.globals,m.init);
        ensure!(origin.is_some(),"actual source origin missing");
        for (fid,_) in p.functions.iter().filter(|(f,_)| range.contains(&(f.into_raw().into_u32() as usize))) {
            ensure!(ryupy_mir::source_provenance::for_function(&p.globals,fid).is_none_or(|v|Some(v)==origin),"function/source owner mismatch");
        }
        let mut names=BTreeMap::new();
        for e in &m.exports {
            ensure!(names.insert(e.name.clone(),e.value).is_none() && matches!(p.globals[e.value].storage,GlobalStorage::LegacyStatic),"duplicate or nonlegacy export");
            ensure!(export_owner.insert(e.value,i).is_none_or(|old|old==i),"cross-owner export slot alias");
        }
        export_names.push(names);
        ensure!(by_name.insert(s.name.clone(),i).is_none(),"duplicate module identity");
        owners.push(Owner {id:i,name:s.name.clone(),parent:None,source_sha256:format!("{:x}",Sha256::digest(s.text.as_bytes())),logical:s.logical_source.clone(),init:m.init.into_raw().into_u32(),function_range:range.clone()});
        next=range.end;
    }
    ensure!(next==p.functions.len(),"actual source ranges incomplete");
    for o in &mut owners {
        if let Some((parent,_))=o.name.rsplit_once('.') {
            let j=*by_name.get(parent).ok_or_else(||anyhow::anyhow!("missing hard package parent"))?;
            ensure!(sources[j].kind==SourceKind::Package,"non-package parent");
            o.parent=Some(j);
        }
    }
    let mut warm_pairs=Vec::new();
    let mut seen=HashSet::new();
    for (parent,child) in &p.warm_source_pairs {
        let a=parent.into_raw().into_u32();let b=child.into_raw().into_u32();
        ensure!(seen.insert((a,b)) && owners.get(b as usize).is_some_and(|o|o.parent==Some(a as usize)),"actual warm pair does not match hard package parent");
        warm_pairs.push((a,b));
    }
    let resolve=|name:&str| -> Target {
        if let Some(i)=by_name.get(name) {return Target::HardOwner(*i);}
        if modules::resolve_in(roots,name).is_some() {return Target::Unknown("source_exists_unselected".into());}
        if name.contains('.') && name.split('.').next().is_some_and(|top|modules::resolve_in(roots,top).is_some()) {
            return Target::Unknown("selected_parent_no_certified_child".into());
        }
        if let Some(id)=registrar(name) {
            return if crate::source_probe::runtime_registered_name(name) {Target::NativeCandidate(id)}
                else {Target::Unknown("registrar_missing_lexical_fact".into())};
        }
        Target::Unknown(if crate::source_probe::runtime_registered_name(name) {"unmodeled_native"} else {"not_certified_absent"}.into())
    };
    let requests=sources.iter().map(|s|ryupy_hir::imports::collect_all_imports(&s.parsed.module.body,&s.package)).collect::<Vec<_>>();
    let mut result=Analysis{owners,warm_pairs,sites:Vec::new(),candidate_roots:BTreeSet::from([Registrar::Core]),unresolved:BTreeSet::new(),effects:BTreeMap::new()};
    for (fid,f) in p.functions.iter() {
        let owner=p.source_fn_ranges.iter().position(|r|r.contains(&(fid.into_raw().into_u32() as usize))).unwrap();
        for (bid,b) in f.body.blocks.iter() {
            let bb=bid.into_raw().into_u32();
            for (i,stmt) in b.stmts.iter().enumerate() {
                if let Statement::SetGlobal{dest,..}=stmt {
                    ensure!(export_owner.get(dest).is_none_or(|v|*v==owner),"cross-owner actual export publication");
                }
                let (r,dst)=match stmt {Statement::Assign{dest,value}=>(value,Some(*dest)),Statement::Eval(v)=>(v,None),_=>continue};
                let (op,args)=match r {
                    Rvalue::Call{callee:Callee::Runtime(op),args}=>(*op,args.as_slice()),
                    Rvalue::CallWithArgs{callee:op,..}=>{
                        ensure!(!matches!(op,RuntimeFn::ImportModule|RuntimeFn::ImportAttr),"nonliteral import ABI");
                        *result.effects.entry(format!("runtime-array:{op:?}")).or_default()+=1;continue
                    },
                    Rvalue::DynCallMethod{name,..}=>{*result.effects.entry(format!("dynamic-method:{name}")).or_default()+=1;continue},
                    Rvalue::DynCallValue{..}=>{*result.effects.entry("dynamic-call".into()).or_default()+=1;continue},
                    Rvalue::MakeFunction{..}=>{*result.effects.entry("function-construction".into()).or_default()+=1;continue},
                    _=>continue,
                };
                if !matches!(op,RuntimeFn::ImportModule|RuntimeFn::ImportAttr) {
                    *result.effects.entry(format!("runtime:{op:?}")).or_default()+=1;
                    continue;
                }
                let (module,member)=match (op,args) {
                    (RuntimeFn::ImportModule,[Operand::Const(Constant::Str(m))])=>(m,None),
                    (RuntimeFn::ImportAttr,[Operand::Const(Constant::Str(m)),Operand::Const(Constant::Str(a))])=>(m,Some(a)),
                    _=>anyhow::bail!("actual import operands not static literals"),
                };
                ensure!(module_name_ok(module) && member.is_none_or(|a|module_name_ok(a)&&!a.contains('.')),"invalid literal import identity");
                ensure!(requests[owner].iter().any(|req|
                    req.module==*module && req.name.as_deref()==member.map(String::as_str)
                    || member.is_none() && req.bind_root && req.module.split('.').next()==Some(module.as_str())
                ),"actual import has no matching parsed source site: {} {}",sources[owner].name,module);
                let target=resolve(module);
                let mut parents=Vec::new();
                for (index,_) in module.match_indices('.') {let prefix=&module[..index];parents.push((prefix.to_owned(),resolve(prefix)));}
                let export_slot=match target {Target::HardOwner(n)=>member.and_then(|a|export_names[n].get(a).copied()),_=>None};
                let attribute_child=member.and_then(|a|{
                    let child=format!("{module}.{a}");
                    // Retain actual known child possibility, even if same-name public export exists.
                    if by_name.contains_key(&child) || modules::resolve_in(roots,&child).is_some() || crate::source_probe::runtime_registered_name(&child) {
                        Some(resolve(&child))
                    } else {None}
                });
                for (name,t) in std::iter::once((module.as_str(),&target)).chain(parents.iter().map(|(n,t)|(n.as_str(),t))) {
                    match t {Target::NativeCandidate(id)=>{result.candidate_roots.insert(*id);},Target::Unknown(_)=>{result.unresolved.insert(name.into());},_=>{}}
                }
                if let Some(t)=&attribute_child {match t {Target::NativeCandidate(id)=>{result.candidate_roots.insert(*id);},Target::Unknown(_)=>{result.unresolved.insert(format!("{module}.{}",member.unwrap()));},_=>{}}}
                // Observe actual direct publication of this import local; not transitive value certification.
                let mut publication_slots=Vec::new();
                if let Some(local)=dst {
                    for after in &b.stmts[i+1..] {
                        if matches!(after,Statement::Assign{dest,..} if *dest==local) {break;}
                        if let Statement::SetGlobal{dest,value:Operand::Local(l)}=after {
                            if *l==local && export_owner.get(dest)==Some(&owner) {publication_slots.push(*dest);}
                        }
                    }
                }
                let regions=f.body.regions.iter().filter(|r| {
                    let start=r.try_start.into_raw().into_u32() as usize;
                    let current=bb as usize;current>=start && current<start+r.try_len
                }).map(|r|format!("{:?} -> {:?}",r.kind,r.handler)).collect();
                result.sites.push(Site{owner,function:fid.into_raw().into_u32(),block:bb,statement:i,module:module.clone(),member:member.cloned(),target,export_slot,attribute_child,parents,regions,publication_slots});
            }
        }
    }
    if result.candidate_roots.contains(&Registrar::ContextTyping) {result.candidate_roots.insert(Registrar::Collections);}
    Ok(result)
}

#[derive(Debug,Clone,PartialEq,Eq)]
enum Producer {
    Import(String,Option<String>),
    Function(u32),
    Other(String),
}
#[derive(Debug)]
struct Publication {
    owner:usize, slot:GlobalId, function:u32, block:u32, site:usize,
    producer:Producer, complete_normal_exits:usize,
}
fn producer_before(b:&ryupy_mir::BasicBlock,site:usize,value:&Operand)->Producer{
    if let Operand::Local(l)=value {
        if let Some(r)=b.stmts[..site].iter().rev().find_map(|s|
            match s {Statement::Assign{dest,value} if dest==l=>Some(value),_=>None}) {
            return match r {
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportModule),args}=>match args.as_slice(){
                    [Operand::Const(Constant::Str(m))]=>Producer::Import(m.clone(),None),
                    _=>Producer::Other("nonliteral-import".into()),
                },
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportAttr),args}=>match args.as_slice(){
                    [Operand::Const(Constant::Str(m)),Operand::Const(Constant::Str(a))]=>Producer::Import(m.clone(),Some(a.clone())),
                    _=>Producer::Other("nonliteral-importattr".into()),
                },
                Rvalue::MakeFunction{func,..}=>Producer::Function(func.into_raw().into_u32()),
                Rvalue::Call{callee:Callee::Runtime(op),..}=>Producer::Other(format!("runtime:{op:?}")),
                _=>Producer::Other("other-local-definition".into()),
            };
        }
    }
    Producer::Other(match value {Operand::Const(_)=>"constant",Operand::Global(_)=>"global",Operand::Local(_)=>"unknown-block-local",Operand::Array(_)=>"array"}.into())
}
fn explicit_graph(report:&Analysis)->Result<Vec<BTreeSet<usize>>>{
    let mut g=vec![BTreeSet::new();report.owners.len()];
    for site in &report.sites {
        // A source function may invoke import while its caller's init is active;
        // this first actual scope knows only top-level explicit import sites.
        ensure!(site.function==report.owners[site.owner].init,"non-init import order not certified");
        if let Target::HardOwner(t)=site.target{g[site.owner].insert(t);}
        if let Some(Target::HardOwner(t))=site.attribute_child{g[site.owner].insert(t);}
    }
    Ok(g)
}
fn reaches(g:&[BTreeSet<usize>],from:usize,to:usize)->bool{
    let mut visited=BTreeSet::new();let mut stack=vec![from];
    while let Some(i)=stack.pop(){if !visited.insert(i){continue;}if i==to{return true;}stack.extend(g[i].iter().copied());}
    false
}

// Only actual statically typed CLR i64/bool values. Unknown or differing
// type always widens, no dynamic Python operator, no source-version guess.
#[derive(Debug,Clone,Copy,PartialEq,Eq,PartialOrd,Ord)]
enum Primitive { I64(i64), Bool(bool) }
type Constants=Option<BTreeSet<Primitive>>;
#[derive(Clone,Debug,PartialEq,Eq)]
struct MustState { published:bool, locals:Vec<Constants> }
fn constants(v:&Operand,locals:&[Constants])->Constants {
    match v {
        Operand::Const(Constant::I64(n))=>Some(BTreeSet::from([Primitive::I64(*n)])),
        Operand::Const(Constant::Bool(b))=>Some(BTreeSet::from([Primitive::Bool(*b)])),
        Operand::Local(id)=>locals[id.into_raw().into_u32() as usize].clone(),
        _=>None,
    }
}
fn join_const(a:&Constants,b:&Constants)->Constants{
    match (a,b){
        (Some(a),Some(b))=>{let x=a.union(b).copied().collect::<BTreeSet<_>>();if x.len()<=8{Some(x)}else{None}},
        _=>None,
    }
}
fn primitive_result(r:&Rvalue,locals:&[Constants],ty:&ryupy_mir::MirType)->Constants {
    let x=match r {
        Rvalue::Use(v)=>constants(v,locals),
        Rvalue::Binary{op:ryupy_mir::BinOp::Eq|ryupy_mir::BinOp::Ne,lhs,rhs}=>{
            let a=constants(lhs,locals)?;let b=constants(rhs,locals)?;let mut out=BTreeSet::new();
            for x in &a{for y in &b{
                let same=match (x,y){(Primitive::I64(x),Primitive::I64(y))=>x==y,(Primitive::Bool(x),Primitive::Bool(y))=>x==y,_=>return None};
                out.insert(Primitive::Bool(if matches!(r,Rvalue::Binary{op:ryupy_mir::BinOp::Eq,..}){same}else{!same}));
            }}
            Some(out)
        }
        _=>None,
    }?;
    if x.iter().all(|v|matches!((ty,v),(ryupy_mir::MirType::I64,Primitive::I64(_))|(ryupy_mir::MirType::Bool,Primitive::Bool(_)))){Some(x)}else{None}
}
fn merge_state(old:&mut Option<MustState>,new:&MustState)->bool{
    let merged=if let Some(v)=old.as_ref(){MustState{published:v.published&&new.published,locals:v.locals.iter().zip(&new.locals).map(|(a,b)|join_const(a,b)).collect()}}else{new.clone()};
    if old.as_ref()==Some(&merged){false}else{*old=Some(merged);true}
}

fn publication(p:&LinkedProgram,report:&Analysis,owner:usize,slot:GlobalId,graph:&[BTreeSet<usize>])->Result<Publication>{
    let (_,m)=p.modules.iter().nth(owner).unwrap();
    let e=m.exports.iter().find(|e|e.value==slot).ok_or_else(||anyhow::anyhow!("not actual export"))?;
    ensure!(matches!(e.guard,ryupy_mir::ExportGuard::ValueSentinel),"non-sentinel export not certified");
    let init=m.init;let f=&p.functions[init];let entry=f.body.entry.into_raw().into_u32();
    let mut reset=None;let mut pubsite=None;
    for (fid,fun) in p.functions.iter(){
        for (bid,b) in fun.body.blocks.iter(){
            for (i,s) in b.stmts.iter().enumerate(){
                if let Statement::SetGlobal{dest,value}=s {
                    if *dest!=slot{continue;}
                    ensure!(fid==init,"non-init write of export slot");
                    if matches!(value,Operand::Const(Constant::Null)){
                        ensure!(reset.replace((bid.into_raw().into_u32(),i)).is_none(),"multiple reset");
                    }else{
                        ensure!(pubsite.replace((bid.into_raw().into_u32(),i,producer_before(b,i,value))).is_none(),"multiple actual export publications");
                    }
                }
            }
        }
    }
    let (block,site,producer)=pubsite.ok_or_else(||anyhow::anyhow!("no actual value publication"))?;
    // This is only about the unique value after a SUCCESSFULLY completed
    // initializer, never the unbound/active/failed state. Compiler leaves
    // many real function/class LegacyStatic export slots at CLR initial null,
    // without an explicit SetGlobal Null. Any actual reset, if present, must
    // still be unique and in the true entry prelude.
    if let Some((reset_block,reset_i))=reset {
        ensure!(reset_block==entry && (block!=entry || reset_i<site),"late or non-entry reset");
        let entry_body=&f.body.blocks[f.body.entry];
        let trace=entry_body.stmts.iter().position(|s|matches!(s,Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),..},..}))
            .ok_or_else(||anyhow::anyhow!("no actual source entry prologue"))?;
        ensure!(reset_i<trace,"reset not in original compiler prelude");
    }

    // Definite publication + finite typed primitive state. Exceptional edges
    // begin before the actual block's publication; any local assigned within
    // that protected block is invalidated for the entire handler edge.
    // This cannot infer a constant written before/after a potentially throwing
    // statement. Handler's concrete typed assignments may establish it again.
    let n=f.body.blocks.len();let mut before=vec![None::<MustState>;n];
    before[entry as usize]=Some(MustState{published:false,locals:vec![None;f.body.locals.len()]});
    let mut todo=vec![f.body.entry];let mut visits=0;
    while let Some(bid)=todo.pop(){
        visits+=1;ensure!(visits<=n*64+64,"publication CFG budget");
        let j=bid.into_raw().into_u32();let Some(input)=before[j as usize].clone() else {continue;};
        let body=&f.body.blocks[bid];let mut out=input.clone();let mut exceptional=input;
        for stmt in &body.stmts {
            if let Statement::Assign{dest,value}=stmt {
                let k=dest.into_raw().into_u32() as usize;
                exceptional.locals[k]=None;
                out.locals[k]=primitive_result(value,&out.locals,&f.body.locals[*dest].ty);
            }
        }
        out.published|=j==block;
        let mut edge=|target:ryupy_mir::BlockId,value:&MustState|{
            if merge_state(&mut before[target.into_raw().into_u32() as usize],value){todo.push(target);}
        };
        for region in &f.body.regions {
            let first=region.try_start.into_raw().into_u32() as usize;
            if (first..first+region.try_len).contains(&(j as usize)){edge(region.handler,&exceptional);}
        }
        match &body.terminator {
            ryupy_mir::Terminator::Goto(to)=>edge(*to,&out),
            ryupy_mir::Terminator::Branch{cond,then_,else_}=>{
                let known=constants(cond,&out.locals);
                if known.as_ref().is_none_or(|x|x.contains(&Primitive::Bool(true))||x.iter().any(|v|!matches!(v,Primitive::Bool(_)))){edge(*then_,&out);}
                if known.as_ref().is_none_or(|x|x.contains(&Primitive::Bool(false))||x.iter().any(|v|!matches!(v,Primitive::Bool(_)))){edge(*else_,&out);}
            }
            ryupy_mir::Terminator::Return(_) | ryupy_mir::Terminator::Raise{..}=>{},
            _=>anyhow::bail!("unsupported actual initializer terminator"),
        }
    }
    let mut returns=0;
    for (bid,b) in f.body.blocks.iter(){
        let j=bid.into_raw().into_u32();
        if matches!(b.terminator,ryupy_mir::Terminator::Return(_)){
            if let Some(input)=&before[j as usize]{returns+=1;ensure!(input.published||j==block,"normal initializer exit may bypass publication (including EH)");}
        }
    }
    ensure!(returns>0,"no proven normal initializer exit");

    // Implicit child publication is a real runtime write even if MIR has a
    // unique SetGlobal. A same-name hard child must be known initialized in
    // this narrow scope via the exact successful child import producing the
    // parent export, before that final SetGlobal. Do not assume child absent
    // or that a later first child import cannot overwrite the value.
    let child_name=format!("{}.{}",m.name,e.name);
    if let Some(child)=report.owners.iter().find(|o|o.name==child_name) {
        ensure!(child.parent==Some(owner),"same-name child is not actual package child");
        ensure!(matches!(&producer,Producer::Import(module,_) if module==&child_name)
            && !reaches(graph,child.id,owner),"same-name child publication/active stack not certified");
    }
    Ok(Publication{owner,slot,function:init.into_raw().into_u32(),block,site,producer,complete_normal_exits:returns})
}
fn definite_read(p:&LinkedProgram,report:&Analysis,site:&Site,graph:&[BTreeSet<usize>])->Result<Publication>{
    let Target::HardOwner(owner)=site.target else {anyhow::bail!("not actual hard source")};
    let slot=site.export_slot.ok_or_else(||anyhow::anyhow!("no declared export slot"))?;
    ensure!(site.function==report.owners[site.owner].init && !reaches(graph,owner,site.owner),"target can be active on explicit initializer stack");
    publication(p,report,owner,slot,graph)
}


fn index_local(id:ryupy_mir::LocalId)->usize{id.into_raw().into_u32() as usize}
struct ClassCap {
    origin: super::Origin,
    fields: BTreeMap<String,usize>,
    constructors: BTreeSet<(u32,u32,usize)>,
    methods: HashSet<u32>,
}
impl ClassCap {
    fn method(&self,key:&str)->bool{matches!(self.origin.bindings.get(key),Some(super::Fact::Method(_)))}
    fn data(&self,key:&str)->bool{self.fields.contains_key(key)||self.origin.bindings.get(key)==Some(&super::Fact::Plain)}
}

#[derive(Debug,Clone,PartialEq,Eq,PartialOrd,Ord)]
enum Cap {
    Class(usize), Instance(usize),
    Plain, Text(String), Source(usize), Native(String), TraceSource(usize), Metadata(usize,String), Flag(Box<Cap>),
    Capture(Box<Cap>,String), Unknown,
}
type Caps = BTreeSet<Cap>;
fn one(c:Cap)->Caps { BTreeSet::from([c]) }
fn plain_set()->Caps { one(Cap::Plain) }
fn bad_set()->Caps { one(Cap::Unknown) }
fn plain_value(c:&Caps)->bool { !c.is_empty() && c.iter().all(|x|matches!(x,Cap::Plain|Cap::Text(_))) }
fn plain_closure(values:impl IntoIterator<Item=Caps>)->Caps {
    let mut pending=false;
    for v in values { if v.is_empty(){pending=true;} else if !plain_value(&v){return bad_set();} }
    if pending {Caps::new()}else{plain_set()}
}
fn merge_cap(to:&mut Caps,from:Caps)->bool {
    if to.contains(&Cap::Unknown){return false;}
    let old=to.clone();
    if from.contains(&Cap::Unknown){*to=bad_set();return *to!=old;}
    to.extend(from);
    if to.contains(&Cap::Plain){to.retain(|a|!matches!(a,Cap::Text(_)));}
    if to.len()>512{*to=bad_set();}
    *to!=old
}
fn authority_name(name:&str)->bool {
    matches!(name,"__import__"|"__builtins__"|"__spec__"|"__loader__"|"__path__"|"__cached__"|"__dict__"|"__globals__"|"__closure__"|"__class__"|
        "__mro__"|"__subclasses__"|"__getattribute__"|"__getattr__"|"__setattr__"|"__delattr__"|
        "globals"|"locals"|"vars"|"dir"|"getattr"|"setattr"|"delattr"|"hasattr"|"exec"|"eval"|"compile"|
        "import_module"|"find_spec"|"modules"|"meta_path"|"path_hooks"|"path_importer_cache")
}
fn builtin_contract(n:&str)->bool {
    matches!(n,"print"|"range"|"len"|"int"|"float"|"str"|"bool"|"round"|"abs"|"ord"|"chr"|
        "tuple"|"list"|"dict"|"set"|"frozenset"|"min"|"max"|"enumerate"|"map"|"isinstance"|
        "issubclass"|"repr"|"bytes"|"bytearray"|"object"|"Ellipsis"|"property"|"staticmethod"|"classmethod")
        || ryupy_mir::EXCEPTION_TYPE_NAMES.contains(&n)
}
// Actual runtime group native member effects; never an external Python package
// name. This test checks source confinement under these explicit contracts;
// their actual runtime/return authority closure must be established separately.
fn native_member_contract(m:&str,n:&str)->bool {
    matches!((m,n),
        ("__future__","division"|"annotations")|("sys","version_info")|("os","environ"|"getenv")
        |("functools","lru_cache")|("warnings","warn"))
}
fn ordinary_member_contract(name:&str)->bool {
    matches!(name,"get"|"split"|"encode"|"format")
}
// Limit implicit attribute traversal inside native string formatter.
// Only literal non-nested positional or named fields; no arbitrary object walk.
fn simple_format_text(s:&str)->bool {
    let b=s.as_bytes();let mut i=0;
    while i<b.len() {
        if b[i]==b'{' {
            if b.get(i+1)==Some(&b'{'){i+=2;continue;}
            let start=i+1;let Some(end)=b[start..].iter().position(|x|*x==b'}').map(|j|j+start)else{return false;};
            let field=&b[start..end];
            let parts=field.split(|x|*x==b'!').collect::<Vec<_>>();
            if parts.len()>2 || parts.len()==2&&!(parts[1]==b"r"||parts[1]==b"s"||parts[1]==b"a") ||
                !parts[0].iter().all(|x|x.is_ascii_alphanumeric()||*x==b'_'){return false;}
            i=end+1;
        } else if b[i]==b'}' {
            if b.get(i+1)!=Some(&b'}'){return false;} i+=2;
        } else {i+=1;}
    }
    true
}
#[derive(Debug,Clone)]
struct MetadataSite {
    owner:usize, function:usize, block:u32, produce:usize, store:usize,
    local:ryupy_mir::LocalId, slot:GlobalId, key:String,
}
fn metadata_sites(p:&LinkedProgram,report:&Analysis)->Result<BTreeMap<GlobalId,MetadataSite>>{
    let mut result=BTreeMap::new();
    for (owner,(_,m)) in p.modules.iter().enumerate(){
        let func=&p.functions[m.init];let bid=func.body.entry;let block=&func.body.blocks[bid];
        let mut keys=BTreeSet::new();
        for (i,s) in block.stmts.iter().enumerate(){
            let Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ModuleMetadata),args}}=s else{continue;};
            let [Operand::Const(Constant::Str(name)),Operand::Const(Constant::Str(key))]=args.as_slice() else{anyhow::bail!("compiler metadata literal args")};
            ensure!(m.name==*name&&report.owners[owner].init==m.init.into_raw().into_u32()&&matches!(key.as_str(),"__spec__"|"__loader__"|"__cached__"|"__path__")&&keys.insert(key.clone()),"actual module metadata owner or key");
            let slot=m.exports.iter().find(|e|e.name==*key).ok_or_else(||anyhow::anyhow!("missing actual metadata export"))?.value;
            let stores=block.stmts.iter().enumerate().skip(i+1).take_while(|(_,x)|!matches!(x,Statement::Assign{dest:l,..} if l==dest))
                .filter_map(|(j,x)|matches!(x,Statement::SetGlobal{dest:g,value:Operand::Local(l)} if *g==slot&&l==dest).then_some(j)).collect::<Vec<_>>();
            ensure!(stores.len()==1&&result.insert(slot,MetadataSite{owner,function:m.init.into_raw().into_u32() as usize,block:bid.into_raw().into_u32(),produce:i,store:stores[0],local:*dest,slot,key:key.clone()}).is_none(),"actual metadata publication uniqueness");
        }
        ensure!(keys.len()==4,"actual compiler metadata prelude incomplete: {} {keys:?}",m.name);
    }
    Ok(result)
}
struct AuthorityUniverse<'a>{
    p:&'a LinkedProgram,report:&'a Analysis,graph:&'a [BTreeSet<usize>],classes:&'a [ClassCap],
    absent:&'a BTreeSet<String>,builtin_names:&'a BTreeSet<String>,
    globals:Vec<Caps>,locals:Vec<Vec<Caps>>,metadata:BTreeMap<GlobalId,MetadataSite>,metadata_error:Option<String>,
}
impl<'a> AuthorityUniverse<'a>{
    fn new(p:&'a LinkedProgram,report:&'a Analysis,graph:&'a [BTreeSet<usize>],absent:&'a BTreeSet<String>,builtin_names:&'a BTreeSet<String>,classes:&'a [ClassCap])->Self{
        let locals=p.functions.iter().map(|(fid,f)|{
            let mut l=vec![Caps::new();f.body.locals.len()];
            for id in f.params.iter().chain(f.dynamic_origin.iter().map(|o|&o.owner)){l[index_local(*id)]=plain_set();}
            for (c,class) in classes.iter().enumerate(){if class.methods.contains(&fid.into_raw().into_u32())&& let Some(receiver)=f.params.first(){l[index_local(*receiver)]=one(Cap::Instance(c));}}
            l
        }).collect();
        let (metadata,metadata_error)=match metadata_sites(p,report){Ok(m)=>(m,None),Err(e)=>(BTreeMap::new(),Some(format!("{e:#}")))};
        Self{p,report,graph,absent,builtin_names,classes,globals:vec![Caps::new();p.globals.len()],locals,metadata,metadata_error}
    }
    fn value(&self,f:usize,value:&Operand)->Caps{
        match value{
            Operand::Const(Constant::Str(s))=>one(Cap::Text(s.clone())),
            Operand::Const(_)=>plain_set(),
            Operand::Local(l)=>self.locals[f][index_local(*l)].clone(),
            Operand::Global(g)=>if matches!(self.p.globals[*g].storage,GlobalStorage::CodeSource{..}){bad_set()}else{self.globals[g.into_raw().into_u32() as usize].clone()},
            Operand::Array(a)=>plain_closure(a.iter().map(|v|self.value(f,v))),
        }
    }
    fn member(&self,obj:Cap,name:&str)->Caps{
        if authority_name(name){return bad_set();}
        match obj{
            Cap::Native(m)=>if native_member_contract(&m,name){plain_set()}else{bad_set()},
            Cap::Source(owner)=>{
                let Some((_,m))=self.p.modules.iter().nth(owner)else{return bad_set();};
                let Some(export)=m.exports.iter().find(|e|e.name==name)else{return bad_set();};
                if publication(self.p,self.report,owner,export.value,self.graph).is_err(){return bad_set();}
                self.globals[export.value.into_raw().into_u32() as usize].clone()
            }
            Cap::Instance(c) if self.classes[c].data(name)=>plain_set(),
            Cap::Class(c) if self.classes[c].origin.bindings.get(name)==Some(&super::Fact::Plain)=>plain_set(),
            Cap::Plain|Cap::Text(_)=>bad_set(), // ordinary callable retrieval needs explicit bounded method operation
            _=>bad_set(),
        }
    }
    fn members(&self,obj:Caps,name:&str)->Caps{
        let mut out=Caps::new();for atom in obj{out.extend(self.member(atom,name));}out
    }
    fn imported(&self,f:u32,b:u32,i:usize)->Caps{
        let Some(site)=self.report.sites.iter().find(|s|s.function==f&&s.block==b&&s.statement==i)else{return bad_set();};
        match &site.target{
            Target::HardOwner(owner)=>if site.member.is_some(){
                let Ok(proof)=definite_read(self.p,self.report,site,self.graph)else{return bad_set();};
                self.globals[proof.slot.into_raw().into_u32() as usize].clone()
            }else{one(Cap::Source(*owner))},
            Target::NativeCandidate(_)=>if let Some(n)=&site.member{
                self.member(Cap::Native(site.module.clone()),n)
            }else{one(Cap::Native(site.module.clone()))},
            Target::Unknown(_)=>{
                // Closed native inventory and absence premise explicitly
                // pending. Keep real failing import/EH; no synthetic value.
                if site.module.split('.').next().is_some_and(|s|self.absent.contains(s)) {Caps::new()}else{bad_set()}
            }
        }
    }
    fn arg_string(args:&[Operand],i:usize)->Option<&str>{match args.get(i){Some(Operand::Const(Constant::Str(s)))=>Some(s),_=>None}}
    fn call(&self,f:usize,b:u32,i:usize,callee:Caps,args:&[Operand])->Caps {
        let actual=plain_closure(args.iter().map(|a|self.value(f,a)));
        if actual.is_empty()||actual==bad_set(){return actual;}
        if callee.iter().any(|a|matches!(a,Cap::Class(_))){
            let mut out=Caps::new();for v in callee{if let Cap::Class(c)=v{if self.classes[c].constructors.contains(&(f as u32,b,i)){out.insert(Cap::Instance(c));}else{return bad_set();}}else{return bad_set();}}return out;
        }
        plain_closure([callee,actual])
    }
    fn method(&self,f:usize,receiver:Caps,flags:Option<Caps>,name:&str,args:&[Operand])->Caps{
        if authority_name(name){return bad_set();}
        if let Some(flags)=&flags{
            let expected:Caps=receiver.iter().filter_map(|v|match v{Cap::Capture(a,n) if n==name=>Some(Cap::Flag(a.clone())),_=>None}).collect();
            if flags.is_empty()||receiver.is_empty(){return Caps::new();}
            if expected.len()!=receiver.len()||&expected!=flags{return bad_set();}
        }
        let vals=plain_closure(args.iter().map(|v|self.value(f,v)));
        if vals.is_empty()||vals==bad_set(){return vals;}
        let mut out=Caps::new();
        for v in receiver {
            let atom=match v{Cap::Capture(a,n) if n==name=>*a,other if flags.is_none()=>other,_=>return bad_set()};
            let member=match &atom{
                Cap::Plain|Cap::Text(_) if name=="format"=>{
                    if !matches!(&atom,Cap::Text(s) if simple_format_text(s)){return bad_set();}
                    plain_set()
                }
                Cap::Plain|Cap::Text(_) if name=="encode"=>{
                    if !args.is_empty(){return bad_set();}plain_set()
                }
                Cap::Plain|Cap::Text(_) if ordinary_member_contract(name)=>plain_set(),
                Cap::Instance(c) if self.classes[*c].methods.contains(&(f as u32))&&self.classes[*c].method(name)=>plain_set(), // conditional method return; actual return checked independently below
                _=>self.member(atom,name)
            };
            out.extend(plain_closure([member,vals.clone()]));
        }
        out
    }
    fn runtime(&self,f:usize,b:u32,i:usize,op:RuntimeFn,args:&[Operand])->Caps{
        use RuntimeFn::*;
        let val=|i:usize|args.get(i).map_or_else(bad_set,|a|self.value(f,a));
        match op {
            ImportModule|ImportAttr=>self.imported(f as u32,b,i),
            LoadName|LoadChecked=>{
                let Some(n)=Self::arg_string(args,1)else{return bad_set();};
                if authority_name(n) || self.builtin_names.contains(n)&&!builtin_contract(n){return bad_set();}
                let mut result=val(0);
                // Actual old legacy-global fallback: any missing builtin path
                // may return only one independently declared plain builtin.
                if builtin_contract(n){result.extend(plain_set());}result
            }
            BuiltinFunction|LoadDefaultBuiltin|TypeObject=>{
                if Self::arg_string(args,0).is_some_and(builtin_contract){plain_set()}else{bad_set()}
            }
            DynBuiltin=>{
                if Self::arg_string(args,0).is_none_or(|n|authority_name(n)||!builtin_contract(n)){return bad_set();}
                plain_closure(args.iter().skip(1).map(|v|self.value(f,v)))
            }
            DynGetAttr|PrepareMethod=>Self::arg_string(args,1).map_or_else(bad_set,|n|self.members(val(0),n)),
            IsModule=>val(0).into_iter().filter_map(|a|match a{Cap::Plain|Cap::Text(_)|Cap::Native(_)|Cap::Source(_)=>Some(Cap::Flag(Box::new(a))),Cap::Instance(c) if self.classes[c].methods.contains(&(f as u32))=>Some(Cap::Flag(Box::new(a))),_=>Some(Cap::Unknown)}).collect(),
            CaptureModuleTarget=>Self::arg_string(args,1).map_or_else(bad_set,|n|
                if authority_name(n){bad_set()}else{val(0).into_iter().map(|a|match a{
                    Cap::Plain|Cap::Text(_)|Cap::Source(_)|Cap::Native(_)=>Cap::Capture(Box::new(a),n.into()),Cap::Instance(c) if self.classes[c].methods.contains(&(f as u32))&&self.classes[c].method(n)=>Cap::Capture(Box::new(a),n.into()),_=>Cap::Unknown}).collect()}),
            MakeClass=>{
                self.classes.iter().position(|c|c.origin.function.into_raw().into_u32() as usize==f&&c.origin.block.into_raw().into_u32()==b&&c.origin.birth==i)
                    .map_or_else(bad_set,|c|one(Cap::Class(c)))
            }
            FinalizeOrdinaryClass=>{
                if let Some(c)=self.classes.iter().position(|c|c.origin.function.into_raw().into_u32() as usize==f&&c.origin.block.into_raw().into_u32()==b&&c.origin.finalize==i){
                    if val(0)==one(Cap::Class(c)){plain_set()}else{bad_set()}
                }else{bad_set()}
            }
            SetAttr=>{
                let Some(key)=Self::arg_string(args,1)else{return bad_set();};
                let v=val(2);if v.is_empty(){return Caps::new();}if !plain_value(&v){return bad_set();}
                let recv=val(0);if recv.is_empty(){return Caps::new();}
                let ok=recv.iter().all(|atom|match atom{
                    Cap::Class(c)=>{let o=&self.classes[*c].origin;o.function.into_raw().into_u32() as usize==f&&o.block.into_raw().into_u32()==b&&o.birth<i&&i<o.finalize&&o.bindings.contains_key(key)},
                    Cap::Instance(c)=>self.classes[*c].methods.contains(&(f as u32))&&self.classes[*c].fields.contains_key(key),
                    _=>false,
                });
                if ok{plain_set()}else{bad_set()}
            }
            CallValue|CallValueGeneric=>self.call(f,b,i,val(0),&args[1..]),
            CallCapturedMethod=>{
                let Some(n)=Self::arg_string(args,2)else{return bad_set();};
                // Actual position/keyword arrays all plain. Format's explicit
                // literal receiver checked by method(), encode no kwargs.
                let mut actual_args=Vec::new();
                for a in &args[3..]{if let Operand::Array(xs)=a{actual_args.extend(xs.iter().cloned());}else{return bad_set();}}
                self.method(f,val(1),Some(val(0)),n,&actual_args)
            }
            DynNone|MakeUnbound=>plain_set(),
            ModuleMetadata=>{
                let Some(site)=self.metadata.values().find(|s|s.function==f&&s.block==b&&s.produce==i)else{return bad_set();};
                let (_,owner)=self.p.modules.iter().nth(site.owner).unwrap();
                if Self::arg_string(args,0)==Some(owner.name.as_str())&&Self::arg_string(args,1)==Some(site.key.as_str())&&args.len()==2{
                    one(Cap::Metadata(site.owner,site.key.clone()))
                }else{bad_set()}
            }
            ModuleExecutionSourceWithCode=>{
                let Some((id,func))=self.p.functions.iter().nth(f)else{return bad_set();};
                let [Operand::Global(source),Operand::Const(Constant::Null)]=args else{return bad_set();};
                if func.module_state.is_some()||!self.report.owners.iter().any(|o|o.init==f as u32)||
                    ryupy_mir::source_provenance::for_function(&self.p.globals,id)!=Some(*source)||
                    !matches!(&self.p.globals[*source].storage,GlobalStorage::CodeSource{entry,legacy_entry:Some(_),..} if *entry==id){
                    return bad_set();
                }
                one(Cap::TraceSource(f))
            }
            TracePushWithOrigin=>{
                let Some((_,func))=self.p.functions.iter().nth(f)else{return bad_set();};
                if args.len()!=3||Self::arg_string(args,0)!=Some(func.source_file.as_str()){return bad_set();}
                let origin=val(2);
                if self.report.owners.iter().any(|o|o.init==f as u32){
                    if Self::arg_string(args,1)!=Some("<module>") || origin!=one(Cap::TraceSource(f)){return if origin.is_empty(){Caps::new()}else{bad_set()};}
                    plain_set()
                }else if Self::arg_string(args,1)==Some(func.name.as_str())&&plain_value(&origin){plain_set()}
                else if origin.is_empty(){Caps::new()}else{bad_set()}
            }
            // Compiler traceback/bookkeeping arguments are not an authority
            // source. Treat their outputs as internal plain, not a value grant
            // to arbitrary runtime calls. Existing actual owner is mandatory.
            TracePush|TracePopTo|TraceLine|TraceAttach|TraceCheckDepth
            |TracebackReceive|TracebackHandled|HandlerEnter|HandlerEnterGuard|HandlerLeave
            |ModuleFile
            |FunctionModule|FunctionMetadata|FunctionDefaults|FunctionDefaultsUnobserved
            |CheckGlobalBound => plain_closure(args.iter().map(|o|self.value(f,o))),
            PrintTarget|WriteI64|WriteF64|WriteBool|WriteStr|WriteSep|WriteNewline|WriteObject
            |StrConcat|StrConcat3|DynRichCompareValue|DynTruthy|DynToInt|DynToFloat
            |MakeException|WithCause|RaisePrepare|RaisePrepareExplicit|Reraise|ExceptionMatch
            |MakeList|MakeTuple|MakeDict|MakeSet|MakeSlice|GetItem|SetItem|Contains|Len|IsSame
            |ListAppend|ListExtend|IterStart|IterNextOk|IterValue|UnpackCheck|UnpackSequence
            |ArraySet|ArrayGet|FormatValue|TracebackOf
            =>plain_closure(args.iter().map(|o|self.value(f,o))),
            _=>bad_set(),
        }
    }
    fn rhs(&self,f:usize,b:u32,i:usize,r:&Rvalue)->Caps{
        let plain=|args:&[&Operand]|plain_closure(args.iter().map(|v|self.value(f,v)));
        match r{
            Rvalue::Use(v)|Rvalue::Box{value:v,..}|Rvalue::Unbox{value:v,..}=>self.value(f,v),
            Rvalue::Binary{lhs,rhs,..}|Rvalue::DynBinary{lhs,rhs,..}|Rvalue::DynCompare{lhs,rhs,..}=>plain(&[lhs,rhs]),
            Rvalue::Unary{operand,..}|Rvalue::DynUnary{operand,..}|Rvalue::Cast{operand,..}=>plain(&[operand]),
            Rvalue::DynTruthy{value}|Rvalue::IsBoxedF64{value}|Rvalue::IsBoxedI64{value}|Rvalue::UnboxExactF64{value}|Rvalue::UnboxExactI64{value}=>plain(&[value]),
            Rvalue::Call{callee:Callee::Fn(id),args}=>{
                if self.p.functions.iter().all(|(x,_)|x!=*id){return bad_set();}
                plain_closure(args.iter().map(|o|self.value(f,o)))
            }
            Rvalue::Call{callee:Callee::Runtime(op),args}=>self.runtime(f,b,i,*op,args),
            Rvalue::CallWithArgs{callee,prefix,args}=>{
                if !matches!(callee,RuntimeFn::MakeTuple|RuntimeFn::MakeList|RuntimeFn::MakeDict|RuntimeFn::MakeSet){return bad_set();}
                plain_closure(prefix.iter().chain(args).map(|v|self.value(f,v)))
            }
            Rvalue::DynCallValue{callee,args}=>self.call(f,b,i,self.value(f,callee),args),
            Rvalue::DynCallMethod{captured,obj,name,args}=>self.method(f,self.value(f,obj),captured.as_ref().map(|v|self.value(f,v)),name,args),
            Rvalue::MakeFunction{instance_context:None,func,env,defaults}=>{
                if !env.is_empty()||self.p.functions.iter().all(|(id,_)|id!=*func){return bad_set();}
                plain_closure(defaults.iter().map(|v|self.value(f,v)))
            }
            Rvalue::CatchException=>plain_set(),
            _=>bad_set(),
        }
    }
    fn converged(&mut self)->Result<usize>{
        for round in 1..=128{
            let mut changed=false;
            for (fid,func) in self.p.functions.iter(){
                let f=fid.into_raw().into_u32() as usize;
                for (bid,block) in func.body.blocks.iter(){
                    let b=bid.into_raw().into_u32();
                    for (i,s) in block.stmts.iter().enumerate(){
                        match s {
                            Statement::Assign{dest,value}=>{let v=self.rhs(f,b,i,value);changed|=merge_cap(&mut self.locals[f][index_local(*dest)],v);}
                            Statement::SetGlobal{dest,value} if !matches!(value,Operand::Const(Constant::Null))=>{let v=self.value(f,value);changed|=merge_cap(&mut self.globals[dest.into_raw().into_u32() as usize],v);}
                            _=>{}
                        }
                    }
                }
            }
            if !changed{return Ok(round);}
        }
        anyhow::bail!("source authority universe fixed point budget")
    }
    fn findings(&self,name:&str)->Vec<String>{
        let mut failures=Vec::new();
        if self.metadata.len()!=4*self.p.modules.len(){failures.push(format!("actual compiler metadata prelude not certified {:?}",self.metadata_error));}
        if !self.p.classes.is_empty(){failures.push("actual source class/generator state layout not certified".into());}
        for (fid,func) in self.p.functions.iter(){
            let f=fid.into_raw().into_u32() as usize;
            if func.env.is_some()||func.module_state.is_some(){failures.push(format!("fn={f} external closure/state assumption not certified"));}
            for (bid,block) in func.body.blocks.iter(){
                let b=bid.into_raw().into_u32();
                for (i,s) in block.stmts.iter().enumerate(){
                    match s{
                        Statement::Assign{value,..}|Statement::Eval(value)=>{
                            let cap=self.rhs(f,b,i,value);
                            if cap.iter().any(|a|matches!(a,Cap::TraceSource(_)))&&!matches!(value,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),..}){
                                failures.push(format!("fn={f} bb={b} site={i} trace source moved outside actual producer"));
                            }
                            if cap.iter().any(|a|matches!(a,Cap::Metadata(_, _)))&&!matches!(value,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ModuleMetadata),..}){
                                failures.push(format!("fn={f} bb={b} site={i} metadata capability outside actual prelude producer"));
                            }
                            if cap.contains(&Cap::Unknown) {
                                failures.push(format!("fn={f} bb={b} site={i} {value:?}"));
                            }else if cap.is_empty()&&!matches!(value,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportAttr|RuntimeFn::ImportModule),..} if self.report.sites.iter().any(|s|s.function==f as u32&&s.block==b&&s.statement==i&&matches!(s.target,Target::Unknown(_))&&s.module.split('.').next().is_some_and(|x|self.absent.contains(x)))) {
                                failures.push(format!("fn={f} bb={b} site={i} unproved normal value {value:?}"));
                            }
                            if matches!(s,Statement::Eval(_)) && !cap.is_empty() && !plain_value(&cap){
                                failures.push(format!("fn={f} bb={b} site={i} unexpected discarded authority {cap:?}"));
                            }
                        }
                        Statement::SetField{..}=>failures.push(format!("fn={f} bb={b} site={i} unknown field write")),
                        Statement::SetGlobal{dest,value}=>{
                            let cap=self.value(f,value);
                            if let Some(site)=self.metadata.get(dest) {
                                let exact_store=f==site.function&&b==site.block&&i==site.store&&*dest==site.slot
                                    &&*value==Operand::Local(site.local)&&cap==one(Cap::Metadata(site.owner,site.key.clone()));
                                let initial_null=f==site.function&&b==site.block&&i<site.produce&&*value==Operand::Const(Constant::Null)
                                    &&block.stmts[..site.produce].iter().filter(|s|matches!(s,Statement::SetGlobal{dest:g,..} if g==dest)).count()==1;
                                if !exact_store&&!initial_null{failures.push(format!("fn={f} bb={b} site={i} metadata slot rewrite/escape {} {cap:?}",site.key));}
                            }else if cap.iter().any(|a|match a{Cap::Plain|Cap::Text(_)|Cap::Source(_)|Cap::Native(_)=>false,Cap::Class(c)=>{let o=&self.classes[*c].origin;!(o.slot==*dest&&o.function.into_raw().into_u32() as usize==f&&o.block.into_raw().into_u32()==b&&o.birth+1==i)},_=>true}){
                                failures.push(format!("fn={f} bb={b} site={i} invalid authority global {dest:?} {cap:?}"));
                            }
                        }
                        _=>{}
                    }
                }
                let tested=match &block.terminator{
                    ryupy_mir::Terminator::Return(Some(a))|ryupy_mir::Terminator::Branch{cond:a,..}=>vec![a],
                    ryupy_mir::Terminator::Raise{value,cause}=>value.iter().chain(cause.iter()).collect(),
                    ryupy_mir::Terminator::Suspend{..}=>{failures.push(format!("fn={f} bb={b} generator suspension unknown"));vec![]}
                    _=>vec![],
                };
                for a in tested{let v=self.value(f,a);if !plain_value(&v){failures.push(format!("fn={f} bb={b} authority escape or unproved return/branch/raise {v:?}"));}}
            }
        }
        println!("CONDITIONAL_AUTHORITY_UNIVERSE {name} functions={} failures={} native_contract_proven=false absence_proven=false",self.p.functions.len(),failures.len());
        for x in failures.iter().take(35){println!("AUTHORITY_UNPROVEN {name} {x}");}
        failures
    }
}

#[test]
fn actual_original_class_capability_remaining(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT")else{return;};
    let root=PathBuf::from(root);
    let native_names=BTreeSet::from_iter(ryupy_mir::CLOSED_PACKAGE_NATIVE_NAMES.iter().copied());
    let builtin_names=BTreeSet::from_iter(ryupy_mir::CLOSED_PACKAGE_BUILTIN_NAMES.iter().map(|n|n.to_string()));
    let mut observed=0;let mut actual_class_count=0;
    for name in ["tomli","texttable","docopt"]{
        let case=root.join("cases").join(name);let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut ses=crate::Session::default();let (sources,ei)=modules::load_program(&mut ses,&entry,&[]).unwrap();
        let mut ses=crate::Session::default();let (p,_,_)=crate::compile_linked_locations(&mut ses,&entry,&[],true,None,true).unwrap();
        let report=match analyze(&sources,ei,std::slice::from_ref(&case),&p){Ok(r)=>r,Err(e)=>{println!("ACTUAL_CLASS_CAPABILITY_GRAPH_REFUSAL {name} {e:#}");continue;}};
        let graph=match explicit_graph(&report){Ok(g)=>g,Err(e)=>{println!("ACTUAL_CLASS_CAPABILITY_GRAPH_REFUSAL {name} {e:#}");continue;}};
        let absent=report.unresolved.iter().filter_map(|n|n.split('.').next()).filter(|n|!native_names.contains(n)&&!crate::source_probe::runtime_registered_name(n)&&modules::resolve_in(&[case.clone()],n).is_none()).map(str::to_owned).collect::<BTreeSet<_>>();
        let mut classes=Vec::new();
        for (fid,f) in p.functions.iter(){for (bid,b) in f.body.blocks.iter(){for (i,st) in b.stmts.iter().enumerate(){
            if let Some((label,_))=super::ordinary_birth(st){
                let o=match super::prove(&p,fid,bid,i){Ok(o)=>o,Err(e)=>{println!("CLASS_CAPABILITY_ORIGIN_REFUSAL {name} {label}: {e:#}");continue;}};
                let fields=match super::actual_field_writes(&p,&o){Ok(x)=>x,Err(e)=>{println!("CLASS_CAPABILITY_FIELDS_REFUSAL {name} {label}: {e:#}");continue;}};
                let mut methods=HashSet::new();let mut failed=false;
                for v in o.bindings.values(){if let super::Fact::Method(m)=v{
                    if let Err(e)=super::method_receiver_witness(&p,&o,*m,&fields){println!("CLASS_CAPABILITY_METHOD_REFUSAL {name} {label} {m:?}: {e:#}");failed=true;break;}
                    methods.insert(m.into_raw().into_u32());
                }}
                if failed{continue;}
                let constructors=super::class_constructor_sites(&p,&o).into_iter().map(|(f,b,i)|(f.into_raw().into_u32(),b.into_raw().into_u32(),i)).collect::<BTreeSet<_>>();
                if constructors.is_empty(){println!("CLASS_CAPABILITY_NO_ACTUAL_CONSTRUCTOR {name} {label}");continue;}
                println!("CONDITIONAL_ACTUAL_CLASS_CAPABILITY {name} {label} owner={} slot={:?} methods={} fields={:?} constructors={constructors:?}",o.owner,o.slot,methods.len(),fields);
                classes.push(ClassCap{origin:o,fields,constructors,methods});
            }
        }}}
        let mut baseline=AuthorityUniverse::new(&p,&report,&graph,&absent,&builtin_names,&[]);
        let before_rounds=baseline.converged().unwrap();let before=baseline.findings(&format!("{name}-baseline"));
        let mut candidate=AuthorityUniverse::new(&p,&report,&graph,&absent,&builtin_names,&classes);
        let after_rounds=candidate.converged().unwrap();let after=candidate.findings(&format!("{name}-conditional-class"));
        let old=before.iter().cloned().collect::<BTreeSet<_>>();
        let new=after.iter().cloned().collect::<BTreeSet<_>>();
        println!("ACTUAL_CONDITIONAL_WHOLE_SOURCE_REMAINING {name} functions={} actual_classes={} source_methods={} before={} after={} old_only={} new_only={} rounds={before_rounds}/{after_rounds} native_effect_proven=false full_source_authority=false no_product_plan=true",p.functions.len(),classes.len(),classes.iter().map(|c|c.methods.len()).sum::<usize>(),before.len(),after.len(),old.difference(&new).count(),new.difference(&old).count());
        assert!(!before.is_empty()&&!after.is_empty(),"unexpected success must not grant production admission");
        actual_class_count+=classes.len();observed+=1;
    }
    assert!(observed>=2&&actual_class_count>=1,"insufficient real observations; preserve refusal");
}
