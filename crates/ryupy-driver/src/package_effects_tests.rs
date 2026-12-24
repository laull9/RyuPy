//! Observe exact real linked package provenance and effect sites only; not an admission pass.
use ryupy_mir::{Callee, Rvalue, Statement};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::path::PathBuf;

#[test]
fn observe_real_package_effects() {
    let Some(root) = std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT") else { return; };
    let root = PathBuf::from(root);
    for name in ["wcwidth", "tomli"] {
        let case = root.join("cases").join(name);
        let entry = case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut raw = String::new();
        let mut s = crate::Session::default();
        let (sources, ei) = crate::modules::load_program(&mut s, &entry, &[]).unwrap();
        writeln!(raw, "SOURCE_CASE {name} entry={ei}").unwrap();
        for source in &sources {
            writeln!(raw, "SOURCE {:?} {:?} hard={} candidate={} bytes={} sha={:x}", source.name, source.kind, source.hard, source.candidate, source.text.len(), Sha256::digest(source.text.as_bytes())).unwrap();
        }
        let mut s = crate::Session::default();
        let (p, _, _) = crate::compile_linked_locations(&mut s, &entry, &[], true, None, true).unwrap_or_else(|e| panic!("{e:#} {}", s.render_diagnostics(false)));
        writeln!(raw, "LINKED {name} ranges={:?} warm={:?} classes={} hard_named={:?}", p.source_fn_ranges, p.warm_source_pairs,p.classes.len(),p.hard_named_sources).unwrap();
        for (id,m) in p.modules.iter() {
            writeln!(raw,"OWNER {:?} name={:?} package={:?} is_package={} execution={:?} location={:?} init={:?} provenance={:?}",id,m.name,m.package,m.is_package,m.execution,m.location,m.init,ryupy_mir::source_provenance::for_function(&p.globals,m.init)).unwrap();
            for e in &m.exports {
                writeln!(raw,"EXPORT {:?} {:?}",id,e).unwrap();
            }
        }
        let mut counts = BTreeMap::<String, usize>::new();
        for (fid,f) in p.functions.iter() {
            writeln!(raw,"FUNCTION {:?} {} source={:?} definition={:?} core={:?} global={:?} defaults={:?} origin={:?} env={:?} module_state={:?} params={:?}",fid,f.name,f.source_file,f.definition,f.core,f.function_global,f.defaults_global,f.dynamic_origin,f.env,f.module_state,f.param_meta).unwrap();
            writeln!(raw,"REGIONS {:?} {:?} handler_contracts={:?}",fid,f.body.regions,f.body.source_handler_contracts).unwrap();
            for (bid,b) in f.body.blocks.iter() {
                for (site,stmt) in b.stmts.iter().enumerate() {
                    let r=match stmt { Statement::Assign{value,..}|Statement::Eval(value)=>Some(value),_=>None };
                    if let Some(r)=r {
                        if let Some(op)=match r {Rvalue::Call{callee:Callee::Runtime(op),..}|Rvalue::CallWithArgs{callee:op,..}=>Some(*op),_=>None} {
                            *counts.entry(format!("{op:?}")).or_default()+=1;
                        }
                    }
                    // Entire actual MIR (including data literals) in artifacts, not unbounded job log.
                    writeln!(raw,"STMT {:?} {:?} {site} {:?}",fid,bid,stmt).unwrap();
                }
                writeln!(raw,"TERM {:?} {:?} {:?}",fid,bid,b.terminator).unwrap();
            }
        }
        let receipts=root.join("receipts");
        std::fs::write(receipts.join(format!("{name}-linked.txt")),raw).unwrap();
        println!("PACKAGE_EFFECTS {name} hard={} fns={} warm={:?} classes={} runtime_ops={:?}",p.modules.len(),p.functions.len(),p.warm_source_pairs,p.classes.len(),counts);
    }
}
