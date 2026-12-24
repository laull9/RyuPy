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
