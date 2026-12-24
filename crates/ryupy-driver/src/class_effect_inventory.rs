//! Diagnostic only: actual linked class/generator effect inventory on frozen original source.
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::path::PathBuf;
use ryupy_mir::{Callee, Rvalue, Statement};

#[test]
fn actual_original_class_effect_inventory() {
    let Some(root) = std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT") else {
        return;
    };
    let root = PathBuf::from(root);
    let mut done = 0;
    for name in ["tomli", "texttable", "docopt"] {
        let case = root.join("cases").join(name);
        let entry = case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
        let mut session = crate::Session::default();
        let result = crate::compile_linked_locations(&mut session, &entry, &[], true, None, true);
        let path = root.join("receipts").join(format!("{name}-linked-class-effects.txt"));
        let mut s = String::new();
        let p = match result {
            Ok((p, _, _)) => p,
            Err(e) => {
                writeln!(s, "ACTUAL_LINK_ERROR {e:#?}").unwrap();
                std::fs::write(path, s).unwrap();
                println!("ACTUAL_CLASS_INVENTORY {name} linked=false {e:#?}");
                continue;
            }
        };
        ryupy_mir::source_provenance::require_linked(&p).unwrap();
        writeln!(s, "modules={} classes={} functions={} ranges={:?}", p.modules.len(), p.classes.len(), p.functions.len(), p.source_fn_ranges).unwrap();
        for (i, m) in p.modules.iter() {
            writeln!(s, "MODULE {i:?}: {} {} execution={:?} init={:?}", m.name, m.file, m.execution, m.init).unwrap();
        }
        for (i, c) in p.classes.iter() {
            writeln!(s, "STATIC_CLASS {i:?}: {c:#?}").unwrap();
        }
        let mut ops = BTreeMap::<String, usize>::new();
        let mut suspension_count = 0;
        for (fid, f) in p.functions.iter() {
            let n = fid.into_raw().into_u32() as usize;
            let owner = p.source_fn_ranges.iter().position(|r| r.contains(&n)).unwrap();
            writeln!(s, "FN {fid:?} owner={owner} name={} codegen={} definition={:?} params={:?} env={:?} state={:?} core={:?} function_global={:?}", f.name, f.codegen_name, f.definition, f.param_meta, f.env, f.module_state, f.core, f.function_global).unwrap();
            for (bid, b) in f.body.blocks.iter() {
                for (i, st) in b.stmts.iter().enumerate() {
                    let rv = match st {
                        Statement::Assign {value,..} | Statement::Eval(value) => Some(value),
                        Statement::SetField{..} => {
                            *ops.entry("SetField".into()).or_default() += 1;
                            None
                        },
                        _ => None,
                    };
                    let kind = match rv {
                        Some(Rvalue::Call {callee: Callee::Runtime(op),..}) => format!("{op:?}"),
                        Some(Rvalue::CallWithArgs {callee,..}) => format!("Array:{callee:?}"),
                        Some(Rvalue::DynCallMethod{name,..}) => format!("DynCallMethod:{name}"),
                        Some(Rvalue::DynCallValue{..}) => "DynCallValue".into(),
                        Some(Rvalue::MakeFunction{..}) => "MakeFunction".into(),
                        Some(Rvalue::NewObject{..}) => "NewObject".into(),
                        Some(Rvalue::GetField{..}) => "GetField".into(),
                        Some(Rvalue::MakeStateGenerator{..}) => "MakeStateGenerator".into(),
                        Some(Rvalue::MakeGenerator{..}) => "MakeGenerator".into(),
                        _ => String::new(),
                    };
                    if !kind.is_empty() {
                        *ops.entry(kind).or_default() += 1;
                    }
                    // Save actual complete statement/operands; no classification grants authority.
                    writeln!(s, "BB {bid:?} SITE {i}: {st:?}").unwrap();
                }
                if matches!(b.terminator, ryupy_mir::Terminator::Suspend{..}) {
                    suspension_count += 1;
                }
                writeln!(s, "BB {bid:?} TERM {:?}", b.terminator).unwrap();
            }
        }
        writeln!(s, "EFFECT_COUNTS {ops:#?} suspend={suspension_count}").unwrap();
        std::fs::write(path, s).unwrap();
        println!("ACTUAL_CLASS_INVENTORY {name} linked=true modules={} classes={} funcs={} suspensions={suspension_count} effects={ops:?}", p.modules.len(), p.classes.len(), p.functions.len());
        done += 1;
    }
    assert!(done >= 2, "need at least two actual original linked inventories; preserve exact failures");
}
