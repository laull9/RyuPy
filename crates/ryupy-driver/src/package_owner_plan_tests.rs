//! Development-only actual package dependency plan, no admission or registration change.
//! Exact resolved source owners, package parents and actual linked import/export sites.
//! Unknown/absent and general callable/authority effects are explicitly unresolved.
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

#[test]
fn real_package_owner_import_plan() {
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT") else {return;};
    let root=PathBuf::from(root);
    for name in ["wcwidth","tomli"] {
        let case=root.join("cases").join(name);let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let roots=vec![case.clone()];
        let mut sess=crate::Session::default();let (sources,ei)=modules::load_program(&mut sess,&entry,&[]).unwrap();
        let mut sess=crate::Session::default();let (mut p,_,_)=crate::compile_linked_locations(&mut sess,&entry,&[],true,None,true).unwrap();
        let report=analyze(&sources,ei,&roots,&p).unwrap();
        println!("PACKAGE_PLAN {name} owners={} sites={} roots={:?} unresolved={:?} effects={:?}",report.owners.len(),report.sites.len(),report.candidate_roots,report.unresolved,report.effects);
        for o in &report.owners {println!("PLAN_OWNER {} {} parent={:?} sha={} logical={} init={} range={:?}",o.id,o.name,o.parent,o.source_sha256,o.logical,o.init,o.function_range);}
        for s in &report.sites {println!("PLAN_SITE {:?} {}:{}:{}:{} {:?} {:?} actual_export={:?} child={:?} parents={:?} regions={:?} publication={:?}",s.target,s.owner,s.function,s.block,s.statement,s.module,s.member,s.export_slot,s.attribute_child,s.parents,s.regions,s.publication_slots);}
        if name=="wcwidth" {
            assert_eq!(report.owners.len(),7);assert_eq!(report.sites.len(),21);assert_eq!(report.warm_pairs,vec![(1,6)]);
            assert!(report.unresolved.contains("backports")&&report.unresolved.contains("backports.functools_lru_cache"));
            assert!(report.sites.iter().any(|x|x.owner==0&&x.module=="wcwidth"&&x.member.as_deref()==Some("wcwidth")&&x.export_slot.is_some()&&x.attribute_child==Some(Target::HardOwner(6))));
            assert!(report.sites.iter().any(|x|x.module=="functools"&&x.member.as_deref()==Some("lru_cache")&&!x.regions.is_empty()));
        } else {assert_eq!(report.owners.len(),5);assert_eq!(report.sites.len(),34);assert!(report.warm_pairs.is_empty());}
        assert!(!report.effects.is_empty()); // actual effects are NOT proven.
        // Negative controls mutate real linked owner identity and resolver state.
        let ids=p.modules.iter().map(|(id,_)|id).collect::<Vec<_>>();
        let saved=p.modules[ids[1]].exports[0].value;
        p.modules[ids[1]].exports[0].value=p.modules[ids[0]].exports[0].value;
        assert!(analyze(&sources,ei,&roots,&p).is_err());
        p.modules[ids[1]].exports[0].value=saved;
        p.candidate_modules.push("unknown_candidate".into());
        assert!(analyze(&sources,ei,&roots,&p).is_err());p.candidate_modules.clear();
        if name=="wcwidth" {
            let original=p.warm_source_pairs[0];p.warm_source_pairs[0]=(ids[0],ids[6]);
            assert!(analyze(&sources,ei,&roots,&p).is_err());p.warm_source_pairs[0]=original;
        }
        // Actual import literal substitution cannot acquire authority from a same-type local.
        let mut changed=false;
        for (_,f) in p.functions.iter_mut() {
            for (_,b) in f.body.blocks.iter_mut() {
                for stmt in &mut b.stmts {
                    if let Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportAttr|RuntimeFn::ImportModule),args},..}=stmt {
                        if let Some(Operand::Const(Constant::Str(m)))=args.first_mut() {
                            *m="unwitnessed_import_mutation".into();changed=true;break;
                        }
                    }
                }
                if changed {break;}
            }
            if changed {break;}
        }
        assert!(changed && analyze(&sources,ei,&roots,&p).is_err());
    }
}

// Structural definite publication only, conditional on whole-program module-attribute/
// registry authority proof, not a replacement for ordinary ImportAttr semantics.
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

#[test]
fn actual_package_definite_publication(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT") else{return;};
    let root=PathBuf::from(root);
    for name in ["wcwidth","tomli","conditional_export","cycle_export","child_collision","normal_export"]{
        let case=root.join("cases").join(name);let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let roots=vec![case.clone()];
        let mut s=crate::Session::default();let (sources,ei)=modules::load_program(&mut s,&entry,&[]).unwrap();
        let mut s=crate::Session::default();let (mut p,_,_)=crate::compile_linked_locations(&mut s,&entry,&[],true,None,true).unwrap_or_else(|e|panic!("{name}: {e:#} {}",s.render_diagnostics(false)));
        let report=analyze(&sources,ei,&roots,&p).unwrap();
        let graph=explicit_graph(&report).unwrap();
        let mut good=0;let mut refused=0;
        let mut critical=false;let mut first_refused=String::new();
        for site in &report.sites {
            if site.export_slot.is_none(){continue;}
            match definite_read(&p,&report,site,&graph) {
                Ok(q)=>{
                    good+=1;
                    println!("PUBLICATION_CONDITIONAL {name} caller={} at {}:{}:{} {} {:?} -> owner={} slot={:?} init={} block={} site={} producer={:?} normal_exits={} authority_pending=true",site.owner,site.function,site.block,site.statement,site.module,site.member,q.owner,q.slot,q.function,q.block,q.site,q.producer,q.complete_normal_exits);
                    if name=="wcwidth" && site.owner==0 && site.member.as_deref()==Some("wcwidth"){critical=true;}
                    if name=="tomli" && site.module=="tomli._parser" && site.member.as_deref()==Some("loads"){critical=true;}
                    if name=="normal_export" && site.owner==0{critical=true;}
                }
                Err(e)=>{
                    refused+=1;
                    if site.owner==0{first_refused=e.to_string();}
                    println!("PUBLICATION_REFUSED {name} caller={} at {}:{}:{} {} {:?}: {e}",site.owner,site.function,site.block,site.statement,site.module,site.member);
                }
            }
        }
        println!("PUBLICATION_SUMMARY {name} conditional={good} refused={refused} authority_pending=true complete=false");
        match name {
            "wcwidth"|"tomli"|"normal_export"=>assert!(critical,"critical actual declared export not conditionally established"),
            "conditional_export"=>assert!(first_refused.contains("bypass"),"{first_refused}"),
            "child_collision"=>assert!(first_refused.contains("same-name child"),"{first_refused}"),
            "cycle_export"=>assert!(refused>0,"cyclic initializer incorrectly promoted"),
            _=>unreachable!(),
        }
        if name=="wcwidth"{
            // Actual fallback CFG originally assigns typed I64 state 0 or 1;
            // return state 2 must remain unreachable for child publication proof.
            let child_site=report.sites.iter().find(|x|x.owner==1&&x.module=="wcwidth.wcwidth"&&x.member.as_deref()==Some("wcwidth")).unwrap();
            let publication=definite_read(&p,&report,child_site,&graph).unwrap();
            let mid=p.modules.iter().nth(publication.owner).unwrap().0;
            let child_init=p.modules[mid].init;
            let fallback=report.sites.iter().find(|x|x.module=="backports.functools_lru_cache").unwrap();
            let fallback_bid=p.functions[child_init].body.blocks.iter().find(|(b,_)|b.into_raw().into_u32()==fallback.block).unwrap().0;
            let state_stmt=p.functions[child_init].body.blocks[fallback_bid].stmts.iter().position(|s|matches!(s,Statement::Assign{value:Rvalue::Use(Operand::Const(Constant::I64(0))),..})).unwrap();
            let saved=p.functions[child_init].body.blocks[fallback_bid].stmts[state_stmt].clone();
            if let Statement::Assign{value,..}=&mut p.functions[child_init].body.blocks[fallback_bid].stmts[state_stmt] {*value=Rvalue::Use(Operand::Const(Constant::I64(2)));}
            assert!(definite_read(&p,&report,child_site,&graph).is_err(),"actual mutated return state accepted");
            p.functions[child_init].body.blocks[fallback_bid].stmts[state_stmt]=saved;
            let site=report.sites.iter().find(|x|x.owner==0&&x.member.as_deref()==Some("wcwidth")).unwrap();
            let q=definite_read(&p,&report,site,&graph).unwrap();
            let module_id=p.modules.iter().nth(q.owner).unwrap().0;let init=p.modules[module_id].init;
            let bid=p.functions[init].body.blocks.iter().find(|(id,_)|id.into_raw().into_u32()==q.block).unwrap().0;
            p.functions[init].body.blocks[bid].stmts.push(Statement::SetGlobal{dest:q.slot,value:Operand::Const(Constant::Null)});
            assert!(definite_read(&p,&report,site,&graph).is_err(),"post-publication reset accepted");
        }
    }
}

// Conditional callable identity only. Native export immutability, actual absence
// and whole-program callback/effect/argument proof remain separate obligations.
#[derive(Debug,Clone,PartialEq,Eq)]
enum ValueProof {
    Null, None, Int(i64), Bool(bool), Text(String), Builtin(String),
    SourceFn{fid:u32,defaults:Vec<ValueProof>},
    NativeLruFactory,
    LruDecorator{maxsize:Option<i64>,typed:bool},
    WrappedLru{source:Box<ValueProof>,maxsize:Option<i64>,typed:bool},
}
struct CallableProof<'a>{
    p:&'a LinkedProgram,report:&'a Analysis,graph:&'a [BTreeSet<usize>],
    // Explicit hypotheses for this diagnostic. Not authorized by spelling or by
    // observed CP execution; later compiler certificate must license them.
    absent:&'a BTreeSet<String>,
}
impl<'a> CallableProof<'a>{
    fn source_import_absent(&self,owner:usize,fid:u32,bb:u32,i:usize)->bool{
        let Some((_,fun))=self.p.functions.iter().nth(fid as usize)else{return false;};
        let Some((_,block))=fun.body.blocks.iter().find(|(bid,_)|bid.into_raw().into_u32()==bb)else{return false;};
        let Some(Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(op),args},..})=block.stmts.get(i)else{return false;};
        self.report.sites.iter().find(|s|s.owner==owner&&s.function==fid&&s.block==bb&&s.statement==i)
            .is_some_and(|s|
                (matches!((op,args.as_slice()),(RuntimeFn::ImportModule,[Operand::Const(Constant::Str(m))]) if m==&s.module&&s.member.is_none())
                    ||matches!((op,args.as_slice()),(RuntimeFn::ImportAttr,[Operand::Const(Constant::Str(m)),Operand::Const(Constant::Str(a))]) if m==&s.module&&s.member.as_deref()==Some(a.as_str())))
                && matches!(&s.target,Target::Unknown(reason) if reason=="not_certified_absent")
                && std::iter::once((s.module.as_str(),&s.target)).chain(s.parents.iter().map(|(n,t)|(n.as_str(),t)))
                .any(|(n,t)|self.absent.contains(n)&&matches!(t,Target::Unknown(reason) if reason=="not_certified_absent")))
    }
    fn native_factory_producer(&self,owner:usize,bid:ryupy_mir::BlockId,i:usize,value:&Operand)->bool{
        let (_,m)=self.p.modules.iter().nth(owner).unwrap();
        let body=&self.p.functions[m.init].body.blocks[bid];
        let Operand::Local(local)=value else{return false;};
        let Some((def,_))=body.stmts[..i].iter().enumerate().rev().find(|(_,s)|matches!(s,Statement::Assign{dest,..} if dest==local)) else{return false;};
        let actual=matches!(&body.stmts[def],Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportAttr),args},..}
            if matches!(args.as_slice(),[Operand::Const(Constant::Str(m)),Operand::Const(Constant::Str(n))] if m=="functools"&&n=="lru_cache"));
        actual&&self.report.sites.iter().any(|s|s.owner==owner&&s.function==m.init.into_raw().into_u32()&&s.block==bid.into_raw().into_u32()&&s.statement==def&&s.module=="functools"&&s.member.as_deref()==Some("lru_cache")&&s.target==Target::NativeCandidate(Registrar::Functools))
    }
    fn factory_before(&self,owner:usize,slot:GlobalId,target_block:ryupy_mir::BlockId,target_i:usize)->Result<()>{
        let (_,m)=self.p.modules.iter().nth(owner).unwrap();let f=&self.p.functions[m.init];
        let fid=m.init.into_raw().into_u32();
        ensure!(m.exports.iter().any(|e|e.value==slot&&e.name=="lru_cache"),"native factory actual source slot identity");
        // All writes in true owner init. We do not approve arbitrary later
        // attribute writes/callback effects; that is still a separate obligation.
        for (other,fun) in self.p.functions.iter(){
            if other==m.init{continue;}
            for (_,b) in fun.body.blocks.iter(){
                ensure!(!b.stmts.iter().any(|s|matches!(s,Statement::SetGlobal{dest,..} if *dest==slot)),"native factory slot modified outside init");
            }
        }
        let mut before=vec![None::<MustState>;f.body.blocks.len()];
        before[f.body.entry.into_raw().into_u32() as usize]=Some(MustState{published:false,locals:vec![None;f.body.locals.len()]});
        let mut todo=vec![f.body.entry];let mut visits=0;
        while let Some(bid)=todo.pop(){
            visits+=1;ensure!(visits<=f.body.blocks.len()*64+64,"factory flow budget");
            let j=bid.into_raw().into_u32();let Some(mut out)=before[j as usize].clone()else{continue;};
            let mut exception=out.clone();let b=&f.body.blocks[bid];let mut normal=true;
            for (i,stmt) in b.stmts.iter().enumerate(){
                if let Statement::Assign{dest,value}=stmt{
                    let k=dest.into_raw().into_u32() as usize;
                    exception.locals[k]=None;
                    if self.source_import_absent(owner,fid,j,i){
                        // Conditional no successful normal result; exceptional
                        // edge stays. No actual CIL/source is changed.
                        normal=false;break;
                    }
                    out.locals[k]=primitive_result(value,&out.locals,&f.body.locals[*dest].ty);
                }
                if let Statement::SetGlobal{dest,value}=stmt{
                    if *dest==slot{
                        exception.published=false; // any partial write may invalidate on EH
                        out.published=self.native_factory_producer(owner,bid,i,value);
                    }
                }
            }
            let mut edge=|target:ryupy_mir::BlockId,value:&MustState|{
                if merge_state(&mut before[target.into_raw().into_u32() as usize],value){todo.push(target);}
            };
            for reg in &f.body.regions{
                let first=reg.try_start.into_raw().into_u32() as usize;
                if (first..first+reg.try_len).contains(&(j as usize)){edge(reg.handler,&exception);}
            }
            if !normal{continue;}
            match &b.terminator{
                ryupy_mir::Terminator::Goto(to)=>edge(*to,&out),
                ryupy_mir::Terminator::Branch{cond,then_,else_}=>{
                    let known=constants(cond,&out.locals);
                    if known.as_ref().is_none_or(|x|x.contains(&Primitive::Bool(true))||x.iter().any(|v|!matches!(v,Primitive::Bool(_)))){edge(*then_,&out);}
                    if known.as_ref().is_none_or(|x|x.contains(&Primitive::Bool(false))||x.iter().any(|v|!matches!(v,Primitive::Bool(_)))){edge(*else_,&out);}
                }
                ryupy_mir::Terminator::Return(_) | ryupy_mir::Terminator::Raise{..}=>{},
                _=>anyhow::bail!("unsupported factory CFG terminator"),
            }
        }
        let mut state=before[target_block.into_raw().into_u32() as usize].clone().ok_or_else(||anyhow::anyhow!("factory-use point unreachable"))?;
        for (i,s) in f.body.blocks[target_block].stmts[..target_i].iter().enumerate(){
            ensure!(!self.source_import_absent(owner,fid,target_block.into_raw().into_u32(),i),"factory use after absent normal path");
            if let Statement::SetGlobal{dest,value}=s{if *dest==slot{state.published=self.native_factory_producer(owner,target_block,i,value);}}
        }
        ensure!(state.published,"native decorator binding not definite on all normal predecessors");
        Ok(())
    }
    fn operand(&self,owner:usize,bid:ryupy_mir::BlockId,at:usize,o:&Operand,budget:usize)->Result<ValueProof>{
        ensure!(budget>0,"value def-use depth");
        let (_,m)=self.p.modules.iter().nth(owner).unwrap();
        let f=&self.p.functions[m.init];let b=&f.body.blocks[bid];
        Ok(match o{
            Operand::Const(Constant::Null)=>ValueProof::Null,
            Operand::Const(Constant::None)=>ValueProof::None,
            Operand::Const(Constant::I64(v))=>ValueProof::Int(*v),
            Operand::Const(Constant::Bool(v))=>ValueProof::Bool(*v),
            Operand::Const(Constant::Str(v))=>ValueProof::Text(v.clone()),
            Operand::Local(l)=>{
                let (i,r)=b.stmts[..at].iter().enumerate().rev().find_map(|(i,s)|match s{Statement::Assign{dest,value} if dest==l=>Some((i,value)),_=>None})
                    .ok_or_else(||anyhow::anyhow!("value lacks exact prior same-block definition"))?;
                self.rvalue(owner,bid,i,r,budget-1)?
            }
            _=>anyhow::bail!("value identity unsupported"),
        })
    }
    fn rvalue(&self,owner:usize,bid:ryupy_mir::BlockId,i:usize,r:&Rvalue,budget:usize)->Result<ValueProof>{
        ensure!(budget>0,"rvalue budget");
        let (_,m)=self.p.modules.iter().nth(owner).unwrap();
        let op=|o:&Operand|self.operand(owner,bid,i,o,budget-1);
        Ok(match r{
            Rvalue::Use(v)|Rvalue::Box{value:v,..}=>op(v)?,
            Rvalue::MakeFunction{instance_context:None,func,env,defaults}=>{
                let target=&self.p.functions[*func];
                ensure!(env.is_empty()&&target.env.is_none()&&target.module_state.is_none()&&self.report.owners[owner].function_range.contains(&(func.into_raw().into_u32() as usize))
                    && ryupy_mir::source_provenance::for_function(&self.p.globals,*func)==ryupy_mir::source_provenance::for_function(&self.p.globals,m.init)
                    && target.param_meta.len()==defaults.len(),"actual source function owner/env/default identity");
                let mut values=Vec::new();
                for (p,d) in target.param_meta.iter().zip(defaults){
                    let v=op(d)?;
                    ensure!(p.has_default!=(v==ValueProof::Null),"actual default mask mismatch");
                    ensure!(matches!(v,ValueProof::Null|ValueProof::None|ValueProof::Bool(_)|ValueProof::Int(_)|ValueProof::Text(_)|ValueProof::Builtin(_)),"unknown default value");
                    values.push(v);
                }
                ValueProof::SourceFn{fid:func.into_raw().into_u32(),defaults:values}
            }
            Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynNone),..}=>ValueProof::None,
            Rvalue::Call{callee:Callee::Runtime(RuntimeFn::BuiltinFunction|RuntimeFn::LoadDefaultBuiltin|RuntimeFn::TypeObject),args}=>{
                let [Operand::Const(Constant::Str(name))]=args.as_slice()else{anyhow::bail!("nonliteral builtin default identity");};
                ValueProof::Builtin(name.clone())
            }
            Rvalue::Call{callee:Callee::Runtime(RuntimeFn::LoadName|RuntimeFn::LoadChecked),args}=>{
                let [Operand::Global(slot),Operand::Const(Constant::Str(n))]=args.as_slice()else{anyhow::bail!("not actual global factory load");};
                ensure!(n=="lru_cache","unknown global load identity");
                self.factory_before(owner,*slot,bid,i)?;
                ValueProof::NativeLruFactory
            }
            Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CallValue),args}=>{
                let [callee,Operand::Array(pos),Operand::Array(keys),Operand::Array(values)]=args.as_slice()else{anyhow::bail!("actual CallValue shape not proven");};
                ensure!(keys.len()==values.len(),"keyword arity");
                match op(callee)?{
                    ValueProof::NativeLruFactory=>{
                        ensure!(pos.len()<=1,"unknown lru_cache positional shape");
                        let mut maxsize=Some(128);let mut typed=false;let mut max_explicit=false;let mut typed_explicit=false;
                        let set_max=|o:&Operand|->Result<Option<i64>>{match op(o)?{ValueProof::Int(n)=>Ok(Some(n)),ValueProof::None=>Ok(None),_=>anyhow::bail!("native lru_cache configuration not simple data")}};
                        if let Some(v)=pos.first(){maxsize=set_max(v)?;max_explicit=true;}
                        for (n,v) in keys.iter().zip(values){
                            match n{
                                Operand::Const(Constant::Str(n)) if n=="maxsize"&&!max_explicit=>{maxsize=set_max(v)?;max_explicit=true;}
                                Operand::Const(Constant::Str(n)) if n=="typed"&&!typed_explicit=>{let ValueProof::Bool(b)=op(v)? else{anyhow::bail!("native typed flag unknown");};typed=b;typed_explicit=true;}
                                _=>anyhow::bail!("native decorator keyword not certified"),
                            }
                        }
                        ValueProof::LruDecorator{maxsize,typed}
                    }
                    ValueProof::LruDecorator{maxsize,typed}=>{
                        ensure!(pos.len()==1&&keys.is_empty(),"native decorator application shape");
                        let source=op(&pos[0])?;
                        ensure!(matches!(source,ValueProof::SourceFn{..}),"native decorator target is not real fresh source function");
                        ValueProof::WrappedLru{source:Box::new(source),maxsize,typed}
                    }
                    _=>anyhow::bail!("unknown callable factory"),
                }
            }
            _=>anyhow::bail!("unsupported actual value definition {r:?}"),
        })
    }
    fn published(&self,owner:usize,slot:GlobalId,budget:usize)->Result<ValueProof>{
        ensure!(budget>0,"publication recursion budget");
        let q=publication(self.p,self.report,owner,slot,self.graph)?;
        let (_,m)=self.p.modules.iter().nth(owner).unwrap();let f=&self.p.functions[m.init];
        let (bid,b)=f.body.blocks.iter().find(|(b,_)|b.into_raw().into_u32()==q.block).unwrap();
        if let Producer::Import(module,Some(member))=&q.producer{
            let site=self.report.sites.iter().find(|x|x.owner==owner&&x.module==*module&&x.member.as_deref()==Some(member)&&x.publication_slots.contains(&slot)).ok_or_else(||anyhow::anyhow!("real source re-export site absent"))?;
            let next=definite_read(self.p,self.report,site,self.graph)?;
            return self.published(next.owner,next.slot,budget-1);
        }
        let Statement::SetGlobal{value,..}=&b.stmts[q.site]else{anyhow::bail!("actual publication site changed");};
        self.operand(owner,bid,q.site,value,budget-1)
    }
}

#[test]
fn actual_original_callable_identity(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT")else{return;};let root=PathBuf::from(root);
    for name in ["wcwidth","tomli"]{
        let case=root.join("cases").join(name);let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut s=crate::Session::default();let (sources,ei)=modules::load_program(&mut s,&entry,&[]).unwrap();
        let mut s=crate::Session::default();let (mut p,_,_)=crate::compile_linked_locations(&mut s,&entry,&[],true,None,true).unwrap();
        let report=analyze(&sources,ei,&[case],&p).unwrap();let graph=explicit_graph(&report).unwrap();
        let absence=BTreeSet::from(["backports".to_owned()]);
        let members=if name=="wcwidth"{vec!["wcwidth","wcswidth"]}else{vec!["loads","load"]};
        let mut all=Vec::new();
        for member in &members{
            let m=p.modules.iter().nth(1).unwrap().1;let slot=m.exports.iter().find(|e|e.name==*member).unwrap().value;
            let tester=CallableProof{p:&p,report:&report,graph:&graph,absent:&absence};
            let result=tester.published(1,slot,32).unwrap_or_else(|e|panic!("{name}.{member}: {e:#}"));
            println!("CONDITIONAL_CALLABLE_IDENTITY {name}.{member} {result:?} native_identity_absence_authority_pending=true callback_args_pending=true");
            all.push((slot,result));
        }
        if name=="wcwidth"{
            assert!(matches!(&all[0].1,ValueProof::WrappedLru{source,maxsize:Some(1000),typed:false} if matches!(source.as_ref(),ValueProof::SourceFn{fid:8,..})));
            assert!(matches!(&all[1].1,ValueProof::SourceFn{fid:9,..}));
            let none=BTreeSet::new();
            assert!(CallableProof{p:&p,report:&report,graph:&graph,absent:&none}.published(1,all[0].0,32).is_err(),"uncertified absence silently admitted");
            let child_site=report.sites.iter().find(|x|x.owner==1&&x.module=="wcwidth.wcwidth"&&x.member.as_deref()==Some("wcwidth")).unwrap();
            let q=definite_read(&p,&report,child_site,&graph).unwrap();
            let mid=p.modules.iter().nth(q.owner).unwrap().0;let init=p.modules[mid].init;
            let bid=p.functions[init].body.blocks.iter().find(|(b,_)|b.into_raw().into_u32()==q.block).unwrap().0;
            // Actual wrapper application local changed to a literal instead of source Fn.
            let local=match &p.functions[init].body.blocks[bid].stmts[q.site]{Statement::SetGlobal{value:Operand::Local(l),..}=>*l,_=>panic!("actual wrapper publication")};
            let apply=p.functions[init].body.blocks[bid].stmts[..q.site].iter().rposition(|s|matches!(s,Statement::Assign{dest,..} if *dest==local)).unwrap();
            if let Statement::Assign{value:Rvalue::Call{args,..},..}=&mut p.functions[init].body.blocks[bid].stmts[apply]{
                if let Some(Operand::Array(pos))=args.get_mut(1){pos[0]=Operand::Const(Constant::I64(42));}
            }
            assert!(CallableProof{p:&p,report:&report,graph:&graph,absent:&absence}.published(1,all[0].0,32).is_err(),"nonfunction wrapper target accepted");
        }else{
            assert!(matches!(&all[0].1,ValueProof::SourceFn{fid:4,..}));
            assert!(matches!(&all[1].1,ValueProof::SourceFn{..}));
        }
    }
}

// Reachable callable/argument/data shape diagnostic. Conditional publication/
// absence/native provenance hypotheses are explicit; unknown shapes never
// authorize any native registrar. No source, Python semantics or calls changed.
#[derive(Debug,Clone,PartialEq,Eq)]
enum Shape {
    Pending, Unknown, Data, Builtin(String), SourceFn(u32), LruFn(u32),
    SourceModule(usize), NativeModule(String), NativeMember(String,String),
    Environment, LruDecorator, Flag(Box<Shape>), Capture(Box<Shape>,String),
}
impl Shape{
    fn join(&mut self,other:&Self)->bool{
        let next=if matches!(other,Self::Pending)||self==other {self.clone()}else if matches!(self,Self::Pending){other.clone()}else{Self::Unknown};
        if *self==next{false}else{*self=next;true}
    }
    fn data(&self)->bool{*self==Self::Data}
}
fn proof_shape(v:&ValueProof)->Shape{
    match v{
        ValueProof::Null=>Shape::Pending,
        ValueProof::None|ValueProof::Int(_)|ValueProof::Bool(_)|ValueProof::Text(_)=>Shape::Data,
        ValueProof::Builtin(n)=>Shape::Builtin(n.clone()),
        ValueProof::SourceFn{fid,..}=>Shape::SourceFn(*fid),
        ValueProof::WrappedLru{source,..}=>match source.as_ref(){ValueProof::SourceFn{fid,..}=>Shape::LruFn(*fid),_=>Shape::Unknown},
        ValueProof::NativeLruFactory=>Shape::NativeMember("functools".into(),"lru_cache".into()),
        ValueProof::LruDecorator{..}=>Shape::LruDecorator,
    }
}
#[derive(Debug)]
struct Edge{fid:u32,args:Vec<Shape>,mode:&'static str}
struct ShapeClosure<'a>{
    p:&'a LinkedProgram,report:&'a Analysis,proof:&'a CallableProof<'a>,
    written:BTreeSet<GlobalId>,public:Vec<BTreeMap<String,GlobalId>>, stable:BTreeMap<GlobalId,Shape>,
    globals:Vec<Shape>,locals:Vec<Vec<Shape>>,returns:Vec<Shape>,
    defaults:BTreeMap<u32,Vec<Shape>>,reachable:BTreeSet<u32>,
}
fn index_local(id:ryupy_mir::LocalId)->usize{id.into_raw().into_u32() as usize}
impl<'a> ShapeClosure<'a>{
    fn new(p:&'a LinkedProgram,report:&'a Analysis,proof:&'a CallableProof<'a>)->Self{
        let mut public=Vec::new();let mut stable=BTreeMap::new();let mut defaults=BTreeMap::new();
        for (owner,(_,m)) in p.modules.iter().enumerate(){
            let mut map=BTreeMap::new();
            for e in &m.exports {
                map.insert(e.name.clone(),e.value);
                if let Ok(value)=proof.published(owner,e.value,32){
                    let shape=proof_shape(&value);
                    fn source<'a>(v:&'a ValueProof)->Option<(u32,&'a [ValueProof])>{
                        match v{ValueProof::SourceFn{fid,defaults}=>Some((*fid,defaults)),
                            ValueProof::WrappedLru{source:v,..}=>source(v),_=>None}
                    }
                    if let Some((fid,ds))=source(&value){defaults.insert(fid,ds.iter().map(proof_shape).collect());}
                    stable.insert(e.value,shape);
                }
            }
            public.push(map);
        }
        let mut reachable=BTreeSet::new();
        for (_,m) in p.modules.iter(){reachable.insert(m.init.into_raw().into_u32());}
        let locals=p.functions.iter().map(|(_,f)|vec![Shape::Pending;f.body.locals.len()]).collect();
        let written=p.functions.iter().flat_map(|(_,f)|f.body.blocks.iter()).flat_map(|(_,b)|b.stmts.iter()).filter_map(|s|match s{Statement::SetGlobal{dest,value} if !matches!(value,Operand::Const(Constant::Null))=>Some(*dest),_=>None}).collect();
        Self{p,report,proof,written,public,stable,globals:vec![Shape::Pending;p.globals.len()],locals,returns:vec![Shape::Pending;p.functions.len()],defaults,reachable}
    }
    fn val(&self,f:usize,v:&Operand)->Shape{
        match v{
            Operand::Const(Constant::Null)=>Shape::Pending,
            Operand::Const(_)=>Shape::Data,
            Operand::Local(id)=>self.locals[f][index_local(*id)].clone(),
            Operand::Global(id)=>self.stable.get(id).cloned().unwrap_or_else(||self.globals[id.into_raw().into_u32() as usize].clone()),
            Operand::Array(items)=>self.data_values(items.iter().map(|a|self.val(f,a))),
        }
    }
    fn data_values(&self,items:impl IntoIterator<Item=Shape>)->Shape{
        let mut pending=false;
        for x in items{match x{Shape::Data=>{},Shape::Pending=>pending=true,_=>return Shape::Unknown}}
        if pending{Shape::Pending}else{Shape::Data}
    }
    fn site(&self,fid:u32,bid:u32,i:usize)->Option<&Site>{self.report.sites.iter().find(|s|s.function==fid&&s.block==bid&&s.statement==i)}
    fn module(&self,target:&Target,name:&str)->Shape{
        match target{Target::HardOwner(n)=>Shape::SourceModule(*n),Target::NativeCandidate(_)=>Shape::NativeModule(name.into()),Target::Unknown(_)=>Shape::Unknown}
    }
    fn member(&self,obj:&Shape,name:&str)->Shape{
        match obj{
            Shape::Pending=>Shape::Pending,
            Shape::SourceModule(i)=>self.public[*i].get(name).map_or(Shape::Unknown,|slot|self.stable.get(slot).cloned().unwrap_or_else(||self.globals[slot.into_raw().into_u32() as usize].clone())),
            Shape::NativeModule(m) if m=="sys"&&name=="version_info"=>Shape::Data,
            Shape::NativeModule(m) if m=="os"&&name=="environ"=>Shape::Environment,
            Shape::NativeModule(m)=>Shape::NativeMember(m.clone(),name.into()),
            _=>Shape::Unknown,
        }
    }
    fn str(args:&[Operand],i:usize)->Option<&str>{match args.get(i){Some(Operand::Const(Constant::Str(n)))=>Some(n),_=>None}}
    fn array(args:&[Operand],i:usize)->Option<&[Operand]>{match args.get(i){Some(Operand::Array(v))=>Some(v),_=>None}}
    fn source_call(&self,id:u32,mut args:Vec<Shape>,mode:&'static str,edges:&mut Vec<Edge>)->Shape{
        let Some((_,callee))=self.p.functions.iter().nth(id as usize)else{return Shape::Unknown;};
        let n=callee.params.len();
        if args.len()>n {
            if mode=="direct" && callee.dynamic_origin.is_some() && callee.env.is_none() && args.len()==n+1 && args[n]==Shape::SourceFn(id) {args.truncate(n);}
            else{return Shape::Unknown;}
        }
        if mode=="lru-private-source" && args.iter().any(|a|matches!(a,Shape::Unknown|Shape::SourceModule(_)|Shape::NativeModule(_)|Shape::NativeMember(_,_)|Shape::Environment|Shape::SourceFn(_)|Shape::LruFn(_)|Shape::Builtin(_)|Shape::Flag(_)|Shape::Capture(_,_)|Shape::LruDecorator)){
            edges.push(Edge{fid:id,args,mode});return Shape::Unknown;
        }
        edges.push(Edge{fid:id,args,mode});self.returns[id as usize].clone()
    }
    fn invoke(&self,c:Shape,args:Vec<Shape>,edges:&mut Vec<Edge>)->Shape{
        match c{
            Shape::Pending=>Shape::Pending,
            Shape::SourceFn(fid)=>self.source_call(fid,args,"source",edges),
            Shape::LruFn(fid)=>self.source_call(fid,args,"lru-private-source",edges),
            Shape::Builtin(n) if matches!(n.as_str(),"int"|"float"|"str"|"bool"|"len"|"ord"|"round"|"abs")||ryupy_mir::EXCEPTION_TYPE_NAMES.contains(&n.as_str())=>self.data_values(args),
            Shape::NativeMember(m,n) if m=="functools"&&n=="lru_cache"=>{
                match self.data_values(args){Shape::Data=>Shape::LruDecorator,Shape::Pending=>Shape::Pending,_=>Shape::Unknown}
            }
            Shape::LruDecorator=>match args.as_slice(){[Shape::SourceFn(fid)]=>Shape::LruFn(*fid),[Shape::Pending]=>Shape::Pending,_=>Shape::Unknown},
            Shape::NativeMember(m,n) if m=="warnings"&&n=="warn"=>self.data_values(args.into_iter().map(|a|if matches!(a,Shape::Builtin(_)){Shape::Data}else{a})),
            _=>Shape::Unknown,
        }
    }
    fn method(&self,obj:Shape,name:&str,args:Vec<Shape>,edges:&mut Vec<Edge>)->Shape{
        let obj=if let Shape::Capture(base,n)=obj{if n!=name{return Shape::Unknown;}*base}else{obj};
        match obj{
            Shape::Data=>self.data_values(args), // candidate only; actual core sealed-data method effects to verify
            Shape::Environment if name=="get"=>self.data_values(args),
            Shape::SourceModule(_)|Shape::NativeModule(_)=>self.invoke(self.member(&obj,name),args,edges),
            Shape::Pending=>Shape::Pending,
            _=>Shape::Unknown,
        }
    }
    fn builtin(&self,name:&str,f:usize,ops:&[Operand],edges:&mut Vec<Edge>)->Shape{
        let vals=ops.iter().map(|a|self.val(f,a)).collect::<Vec<_>>();
        if name=="map" {
            if let [callee,iter]=vals.as_slice(){
                if iter.data(){
                    return self.invoke(callee.clone(),vec![Shape::Data],edges);
                }
                if *iter==Shape::Pending{return Shape::Pending;}
            }
            return Shape::Unknown;
        }
        if name=="isinstance" {
            return self.data_values(vals.into_iter().map(|v|if matches!(v,Shape::Builtin(_)){Shape::Data}else{v}));
        }
        if matches!(name,"print"|"range"|"len"|"int"|"float"|"bool"|"str"|"round"|"abs"|"ord"|"tuple"|"list"|"min"|"max"|"enumerate"){
            return self.data_values(vals);
        }
        Shape::Unknown
    }
    fn runtime(&self,f:usize,bid:u32,i:usize,op:RuntimeFn,args:&[Operand],edges:&mut Vec<Edge>)->Shape{
        use RuntimeFn::*;
        let val=|i:usize|args.get(i).map_or(Shape::Unknown,|v|self.val(f,v));
        match op{
            ImportModule|ImportAttr=>{
                let Some(s)=self.site(f as u32,bid,i)else{return Shape::Unknown;};
                let m=self.module(&s.target,&s.module);
                if let Some(n)=&s.member{
                    // Native/source getter identities are conditional; an
                    // unlicensed absent target never becomes a value.
                    self.member(&m,n)
                }else{m}
            }
            LoadName|LoadChecked=>{
                if let [Operand::Global(slot),Operand::Const(Constant::Str(name))]=args{
                    if name=="lru_cache"{
                        if let Some(owner)=self.report.owners.iter().find(|o|o.init==f as u32){
                            let body=&self.p.functions.iter().nth(f).unwrap().1.body;
                            if let Some((b,_))=body.blocks.iter().find(|(id,_)|id.into_raw().into_u32()==bid){
                                if self.proof.factory_before(owner.id,*slot,b,i).is_ok(){return Shape::NativeMember("functools".into(),"lru_cache".into());}
                            }
                        }
                    }
                    if !self.written.contains(slot) && (matches!(name.as_str(),"int"|"float"|"str"|"bool"|"len"|"ord"|"round"|"abs"|"range"|"tuple"|"list"|"map"|"enumerate"|"isinstance"|"min"|"max")||ryupy_mir::EXCEPTION_TYPE_NAMES.contains(&name.as_str())) {
                        return Shape::Builtin(name.clone());
                    }
                }
                val(0)
            },
            BuiltinFunction|LoadDefaultBuiltin|TypeObject=>Self::str(args,0).map_or(Shape::Unknown,|n|Shape::Builtin(n.into())),
            DynNone=>Shape::Data,
            DynGetAttr|PrepareMethod=>Self::str(args,1).map_or(Shape::Unknown,|n|self.member(&val(0),n)),
            IsModule=>Shape::Flag(Box::new(val(0))),
            CaptureModuleTarget=>Self::str(args,1).map_or(Shape::Unknown,|n|Shape::Capture(Box::new(val(0)),n.into())),
            CallValue|CallValueGeneric=>{
                let Some(pos)=Self::array(args,1)else{return Shape::Unknown;};
                let Some(keys)=Self::array(args,2)else{return Shape::Unknown;};
                let Some(values)=Self::array(args,3)else{return Shape::Unknown;};
                let callee=val(0);
                if keys.is_empty(){self.invoke(callee,pos.iter().map(|a|self.val(f,a)).collect(),edges)}
                else if matches!(callee,Shape::NativeMember(_,_)|Shape::LruDecorator)&&keys.len()==values.len(){
                    self.invoke(callee,pos.iter().chain(values).map(|a|self.val(f,a)).collect(),edges)
                }else{Shape::Unknown}
            }
            CallCapturedMethod=>{
                let Some(n)=Self::str(args,2)else{return Shape::Unknown;};
                if !matches!((val(0),val(1)),(Shape::Flag(a),Shape::Capture(b,key)) if a==b&&key==n){return Shape::Unknown;}
                let mut vals=Vec::new();
                for a in &args[3..]{
                    if let Operand::Array(values)=a{vals.extend(values.iter().map(|x|self.val(f,x)));}
                    else{vals.push(self.val(f,a));}
                }
                self.method(val(1),n,vals,edges)
            }
            DynBuiltin=>{
                let Some(n)=Self::str(args,0)else{return Shape::Unknown;};
                let Some(pos)=Self::array(args,1)else{return Shape::Unknown;};
                if Self::array(args,2).is_some_and(|k|!k.is_empty()){return Shape::Unknown;}
                self.builtin(n,f,pos,edges)
            }
            MakeSlice=>self.data_values(args.iter().map(|o|if matches!(o,Operand::Const(Constant::Null)){Shape::Data}else{self.val(f,o)})),
            MakeTuple|MakeList|MakeDict|MakeSet|GetItem|SetItem|Contains|IterStart|IterNextOk|IterValue|Len|UnpackSequence|DynRichCompareValue|DynTruthy|DynToInt|StrConcat|StrConcat3|ArrayGet|ArraySet|ListAppend=>self.data_values(args.iter().map(|o|self.val(f,o))),
            IsSame=>Shape::Data,
            _=>Shape::Unknown,
        }
    }
    fn rhs(&self,f:usize,bid:u32,i:usize,r:&Rvalue,edges:&mut Vec<Edge>)->Shape{
        match r{
            Rvalue::Use(v)|Rvalue::Box{value:v,..}|Rvalue::Unbox{value:v,..}=>self.val(f,v),
            Rvalue::Binary{lhs,rhs,..}|Rvalue::DynBinary{lhs,rhs,..}|Rvalue::DynCompare{lhs,rhs,..}=>self.data_values([self.val(f,lhs),self.val(f,rhs)]),
            Rvalue::Unary{operand,..}|Rvalue::DynUnary{operand,..}|Rvalue::Cast{operand,..}=>self.data_values([self.val(f,operand)]),
            Rvalue::DynTruthy{value}=>self.data_values([self.val(f,value)]),
            Rvalue::MakeFunction{func,env,..}=>if env.is_empty(){Shape::SourceFn(func.into_raw().into_u32())}else{Shape::Unknown},
            Rvalue::Call{callee:Callee::Fn(id),args}=>self.source_call(id.into_raw().into_u32(),args.iter().map(|a|self.val(f,a)).collect(),"direct",edges),
            Rvalue::Call{callee:Callee::Runtime(op),args}=>self.runtime(f,bid,i,*op,args,edges),
            Rvalue::CallWithArgs{callee,prefix,args}=>{
                if matches!(callee,RuntimeFn::MakeTuple|RuntimeFn::MakeList|RuntimeFn::MakeDict|RuntimeFn::MakeSet){self.data_values(prefix.iter().chain(args).map(|a|self.val(f,a)))}
                else{self.runtime(f,bid,i,*callee,prefix,edges)}
            }
            Rvalue::DynCallValue{callee,args}=>self.invoke(self.val(f,callee),args.iter().map(|a|self.val(f,a)).collect(),edges),
            Rvalue::DynCallMethod{captured,obj,name,args}=>{
                let receiver=self.val(f,obj);
                if let Some(flag)=captured{
                    if !matches!((self.val(f,flag),receiver.clone()),(Shape::Flag(a),Shape::Capture(b,key)) if a==b&&key==*name){
                        return if receiver==Shape::Pending||self.val(f,flag)==Shape::Pending{Shape::Pending}else{Shape::Unknown};
                    }
                }
                self.method(receiver,name,args.iter().map(|a|self.val(f,a)).collect(),edges)
            },
            _=>Shape::Unknown,
        }
    }
    fn apply_edges(&mut self,edges:Vec<Edge>)->bool{
        let mut changed=false;
        for edge in edges{
            let i=edge.fid as usize;
            let Some((_,f))=self.p.functions.iter().nth(i)else{continue;};
            changed|=self.reachable.insert(edge.fid);
            for (j,p) in f.params.iter().enumerate(){
                let def=self.defaults.get(&edge.fid).and_then(|d|d.get(j)).cloned().unwrap_or(Shape::Unknown);
                let v=edge.args.get(j).cloned().unwrap_or(if def==Shape::Pending{Shape::Unknown}else{def});
                changed|=self.locals[i][index_local(*p)].join(&v);
            }
        }
        changed
    }
    fn converge(&mut self)->Result<usize>{
        // Actual source/native target candidates and application argument shapes.
        // Flow-insensitive widening: no proof of path/receiver/capture/ABI equality.
        for round in 1..=128{
            let mut changed=false;
            for (fid,f) in self.p.functions.iter(){
                let id=fid.into_raw().into_u32();if !self.reachable.contains(&id){continue;}
                let n=id as usize;
                for (bid,b) in f.body.blocks.iter(){
                    let bi=bid.into_raw().into_u32();
                    for (i,s) in b.stmts.iter().enumerate(){
                        let mut edges=Vec::new();
                        match s{
                            Statement::Assign{dest,value}=>{let v=self.rhs(n,bi,i,value,&mut edges);changed|=self.locals[n][index_local(*dest)].join(&v);}
                            Statement::Eval(value)=>{let _=self.rhs(n,bi,i,value,&mut edges);}
                            Statement::SetGlobal{dest,value}=>{let v=self.val(n,value);changed|=self.globals[dest.into_raw().into_u32() as usize].join(&v);}
                            _=>{}
                        }
                        changed|=self.apply_edges(edges);
                    }
                    if let ryupy_mir::Terminator::Return(v)=&b.terminator{
                        let shape=v.as_ref().map_or(Shape::Data,|o|self.val(n,o));changed|=self.returns[n].join(&shape);
                    }
                }
            }
            if !changed{return Ok(round);}
        }
        anyhow::bail!("call closure convergence budget")
    }
    fn report(&self,name:&str){
        let mut dynamic=0;let mut unknown=0;let mut call_edges=0;
        for (fid,f) in self.p.functions.iter(){
            let id=fid.into_raw().into_u32();if !self.reachable.contains(&id){continue;}
            for (bid,b) in f.body.blocks.iter(){let bi=bid.into_raw().into_u32();
                for (i,s) in b.stmts.iter().enumerate(){
                    let r=match s{Statement::Assign{value,..}|Statement::Eval(value)=>value,_=>continue};
                    let relevant=matches!(r,Rvalue::DynCallValue{..}|Rvalue::DynCallMethod{..}|Rvalue::Call{callee:Callee::Fn(_)|Callee::Runtime(RuntimeFn::CallValue|RuntimeFn::CallValueGeneric|RuntimeFn::CallCapturedMethod|RuntimeFn::DynBuiltin),..});
                    if relevant{
                        let mut edges=Vec::new();let shape=self.rhs(id as usize,bi,i,r,&mut edges);
                        dynamic+=1;call_edges+=edges.len();
                        if matches!(shape,Shape::Unknown|Shape::Pending){unknown+=1;println!("CALL_SHAPE_UNPROVEN {name} fn={id} bb={bi} site={i} rvalue={r:?} result={shape:?} edges={edges:?}");}
                        for e in edges{println!("ACTUAL_CALL_CANDIDATE {name} fn={id} bb={bi} site={i} target={} mode={} args={:?}",e.fid,e.mode,e.args);}
                    }
                }
            }
        }
        println!("CALL_SHAPE_SUMMARY {name} reachable={:?} sites={dynamic} unresolved={unknown} edges={call_edges} complete=false",self.reachable);
    }
}
#[test]
fn actual_original_call_shape_closure(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT")else{return;};let root=PathBuf::from(root);
    for name in ["wcwidth","tomli"]{
        let case=root.join("cases").join(name);let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut s=crate::Session::default();let (sources,ei)=modules::load_program(&mut s,&entry,&[]).unwrap();
        let mut s=crate::Session::default();let (p,_,_)=crate::compile_linked_locations(&mut s,&entry,&[],true,None,true).unwrap();
        let report=analyze(&sources,ei,&[case],&p).unwrap();let graph=explicit_graph(&report).unwrap();
        let absent=BTreeSet::from(["backports".into()]);
        let proof=CallableProof{p:&p,report:&report,graph:&graph,absent:&absent};
        let mut shape=ShapeClosure::new(&p,&report,&proof);
        let rounds=shape.converge().unwrap();println!("CALL_SHAPE_CONVERGENCE {name} {rounds}");
        shape.report(name);
        if name=="wcwidth"{assert!(shape.reachable.contains(&8)&&shape.reachable.contains(&9),"actual exported entry callables not discovered");}
        if name=="tomli"{assert!(shape.reachable.contains(&4),"actual loads entry not discovered");}
    }
}

// Conditional whole-source authority universe. Plain is a deep effect property,
// not a Python/.NET type prediction. Every linked function is checked, including
// callbacks and paths never taken by a measured workload. Native effect contracts
// below are *hypotheses* for this developer gate; no plan is emitted.
#[derive(Debug,Clone,PartialEq,Eq,PartialOrd,Ord)]
enum Cap {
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
    p:&'a LinkedProgram,report:&'a Analysis,graph:&'a [BTreeSet<usize>],
    absent:&'a BTreeSet<String>,builtin_names:&'a BTreeSet<String>,
    globals:Vec<Caps>,locals:Vec<Vec<Caps>>,metadata:BTreeMap<GlobalId,MetadataSite>,metadata_error:Option<String>,
}
impl<'a> AuthorityUniverse<'a>{
    fn new(p:&'a LinkedProgram,report:&'a Analysis,graph:&'a [BTreeSet<usize>],absent:&'a BTreeSet<String>,builtin_names:&'a BTreeSet<String>)->Self{
        let locals=p.functions.iter().map(|(_,f)|{
            let mut l=vec![Caps::new();f.body.locals.len()];
            for id in f.params.iter().chain(f.dynamic_origin.iter().map(|o|&o.owner)){l[index_local(*id)]=plain_set();}
            l
        }).collect();
        let (metadata,metadata_error)=match metadata_sites(p,report){Ok(m)=>(m,None),Err(e)=>(BTreeMap::new(),Some(format!("{e:#}")))};
        Self{p,report,graph,absent,builtin_names,globals:vec![Caps::new();p.globals.len()],locals,metadata,metadata_error}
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
    fn call(&self,f:usize,callee:Caps,args:&[Operand])->Caps {
        plain_closure(std::iter::once(callee).chain(args.iter().map(|a|self.value(f,a))))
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
            IsModule=>val(0).into_iter().filter_map(|a|match a{Cap::Plain|Cap::Text(_)|Cap::Native(_)|Cap::Source(_)=>Some(Cap::Flag(Box::new(a))),_=>Some(Cap::Unknown)}).collect(),
            CaptureModuleTarget=>Self::arg_string(args,1).map_or_else(bad_set,|n|
                if authority_name(n){bad_set()}else{val(0).into_iter().map(|a|match a{
                    Cap::Plain|Cap::Text(_)|Cap::Source(_)|Cap::Native(_)=>Cap::Capture(Box::new(a),n.into()),_=>Cap::Unknown}).collect()}),
            CallValue|CallValueGeneric=>self.call(f,val(0),&args[1..]),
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
            Rvalue::DynCallValue{callee,args}=>self.call(f,self.value(f,callee),args),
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
                            }else if cap.iter().any(|a|!matches!(a,Cap::Plain|Cap::Text(_)|Cap::Source(_)|Cap::Native(_))){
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
        for x in failures.iter().take(80){println!("AUTHORITY_UNPROVEN {name} {x}");}
        failures
    }
}
#[test]
fn actual_whole_source_authority_universe(){
    let Some(root)=std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT")else{return;};let root=PathBuf::from(root);
    // Independently exact source literal builtin key census; actual embedded
    // object inventory must corroborate this set before any product permission.
    let builtin_names=BTreeSet::from_iter(include_str!("../../../runtime/RyuPy.Runtime/PyModuleBuiltins.cs").lines()
        .filter_map(|line|line.trim().strip_prefix("values.Set(\"").and_then(|s|s.split('"').next())).map(str::to_owned));
    // Observed exact e1eba compiled registry literal witness (physical gate);
    // test fixture only, production must generate from its actual embedded DLL.
    let native_names=BTreeSet::from(["__future__","_thread","argparse","atexit","base64","binascii","bisect","builtins","codecs","collections","collections.abc","contextlib","copy","dataclasses","datetime","decimal","enum","errno","functools","getopt","gettext","gzip","hashlib","hmac","html","http","http.client","importlib","importlib.machinery","importlib.metadata","importlib.resources","importlib.util","inspect","io","itertools","json","logging","math","operator","optparse","os","os.path","pathlib","random","re","shutil","sqlite3","ssl","stat","string","sys","textwrap","threading","time","traceback","types","typing","unicodedata","unittest","urllib","urllib.error","urllib.parse","urllib.request","warnings","weakref","xml","xml.etree","xml.etree.ElementTree","zipfile","zlib"]);
    for name in ["wcwidth","tomli","cap_alias","cap_reflect","cap_container","cap_module_arg","cap_callback","cap_native_member","cap_format_traversal","cap_metadata_read","cap_metadata_container","cap_metadata_rebind","cap_ordinary_control"]{
        let case=root.join("cases").join(name);let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut s=crate::Session::default();let (sources,ei)=modules::load_program(&mut s,&entry,&[]).unwrap();
        let mut s=crate::Session::default();let (mut p,_,_)=crate::compile_linked_locations(&mut s,&entry,&[],true,None,true).unwrap();
        let report=analyze(&sources,ei,std::slice::from_ref(&case),&p).unwrap();let graph=explicit_graph(&report).unwrap();
        let absent=report.unresolved.iter().filter_map(|n|n.split('.').next()).filter(|n|!native_names.contains(n)&&!crate::source_probe::runtime_registered_name(n)&&modules::resolve_in(&[case.clone()],n).is_none()).map(str::to_owned).collect::<BTreeSet<_>>();
        println!("CONDITIONAL_ABSENCE_CANDIDATES {name} {absent:?}");
        let mut proof=AuthorityUniverse::new(&p,&report,&graph,&absent,&builtin_names);
        println!("AUTHORITY_UNIVERSE_FIXED_POINT {name} {}",proof.converged().unwrap());
        let failures=proof.findings(name);
        if name=="wcwidth"||name=="cap_ordinary_control"{
            assert!(failures.is_empty(),"conditional source authority failures {name}: {failures:?}");
        }else{assert!(!failures.is_empty(),"authority negative unexpectedly admitted {name}");}
        if name=="wcwidth" {
            // Actual owner/provenance identity mutation; preserve original
            // compiled graph and report. Source-provenance validation must
            // reject as well, but the local authority proof fails independently.
            let entry=p.modules[p.entry].init;
            let other=p.globals.iter().find_map(|(id,g)|match &g.storage{GlobalStorage::CodeSource{entry:e,..} if *e!=entry=>Some(id),_=>None}).unwrap();
            let bb=p.functions[entry].body.entry;
            let (pos,carrier,original)=p.functions[entry].body.blocks[bb].stmts.iter().enumerate().find_map(|(i,s)|match s{
                Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),args}}=>Some((i,*dest,args[0].clone())),
                _=>None}).unwrap();
            if let Statement::Assign{value:Rvalue::Call{args,..},..}=&mut p.functions[entry].body.blocks[bb].stmts[pos]{args[0]=Operand::Global(other);}
            let mut bad=AuthorityUniverse::new(&p,&report,&graph,&absent,&builtin_names);bad.converged().unwrap();
            assert!(!bad.findings("mutated-cross-owner-code-source").is_empty());
            if let Statement::Assign{value:Rvalue::Call{args,..},..}=&mut p.functions[entry].body.blocks[bb].stmts[pos]{args[0]=original;}
            let (sink_block,sink_pos)=p.functions[entry].body.blocks.iter().find_map(|(bid,b)|b.stmts.iter().enumerate().find_map(|(i,s)|match s{
                Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::WriteObject),args})|Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::WriteObject),args},..} if !args.is_empty()=>Some((bid,i)),_=>None})).unwrap();
            match &mut p.functions[entry].body.blocks[sink_block].stmts[sink_pos]{Statement::Eval(Rvalue::Call{args,..})|Statement::Assign{value:Rvalue::Call{args,..},..}=>*args.last_mut().unwrap()=Operand::Local(carrier),_=>unreachable!()}
            // This is a compiler-private result local (Dynamic), not the raw
            // CodeSource global. Existing provenance rejects raw owner forgery,
            // but the new authority guard must prevent this legal ABI sink
            // from inspecting the trace context object as a Python value.
            ryupy_mir::source_provenance::require_linked(&p).expect("legacy provenance does not check result-local leak");
            let mut bad=AuthorityUniverse::new(&p,&report,&graph,&absent,&builtin_names);bad.converged().unwrap();
            assert!(!bad.findings("mutated-output-trace-source-token").is_empty());
        }
    }
}
