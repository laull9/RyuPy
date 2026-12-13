//! Drop into a clean scratch ryupy-driver as a cfg(test) module only.
//! Inspect ordinary product MIR, never bypass the AOT rejection or change emitted calls.
use ryupy_mir::{Callee, Constant, GlobalId, ModuleDef, Operand, RuntimeFn, Rvalue, Statement};
use sha2::{Digest, Sha256};

type Site = (&'static str, Option<usize>, Option<&'static [&'static str]>);
const SITES: &[Site] = include!("mapping_sites.in");

fn source_value<'a>(mut at: &'a [Statement], mut value: &'a Operand) -> Option<&'a Operand> {
    while let Operand::Local(id) = value {
        let pos = at.iter().rposition(|s| matches!(s, Statement::Assign { dest, .. } if dest == id))?;
        let Statement::Assign { value: rhs, .. } = &at[pos] else { return None };
        value = match rhs {
            Rvalue::Use(v) | Rvalue::Box { value: v, .. } => v,
            Rvalue::Call { callee: Callee::Runtime(RuntimeFn::LoadName), args } => match args.as_slice() {
                [v @ Operand::Global(_), Operand::Const(Constant::Str(_))] => v,
                _ => return None,
            },
            _ => return None,
        };
        at = &at[..pos];
    }
    Some(value)
}

fn check_slots(before: &[Statement], value: &Operand, expected: &[&str]) -> bool {
    let Operand::Local(id) = value else { return false };
    let Some(pos) = before.iter().rposition(|s| matches!(s, Statement::Assign { dest, .. } if dest == id)) else { return false };
    let Statement::Assign {
        value: Rvalue::CallWithArgs { callee: RuntimeFn::MakeTuple, prefix, args }, ..
    } = &before[pos] else { return false };
    prefix.is_empty() && args.len() == expected.len() &&
        args.iter().zip(expected).all(|(arg, name)| matches!(source_value(&before[..pos], arg),
            Some(Operand::Const(Constant::Str(s))) if s.as_str() == *name))
}

fn witness(module: &ModuleDef, body: &[Statement]) -> bool {
    let export = |name: &str| -> Option<GlobalId> {
        let mut values = module.exports.iter().filter(|item| item.name == name);
        let first = values.next()?;
        values.next().is_none().then_some(first.value)
    };
    let Some(root) = export("Mapping") else { return false };
    let mut published = Vec::new();
    let mut last = 0;
    for (i, stmt) in body.iter().enumerate() {
        let Statement::Assign {
            dest, value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::PrepareOrdinaryMiClass), args },
        } = stmt else { continue };
        let Some(&(name, parent, slots)) = SITES.get(published.len()) else { return false };
        let [Operand::Const(Constant::Str(actual)), Operand::Array(bases)] = args.as_slice() else { return false };
        let [base] = bases.as_slice() else { return false };
        let Some(global) = export(name) else { return false };
        let basis = match parent {
            None => root,
            Some(p) => match published.get(p) { Some(g) => *g, None => return false },
        };
        if i < last || actual != name || published.contains(&global) || root == global ||
            source_value(&body[..i], base) != Some(&Operand::Global(basis)) { return false; }
        let mut state = 0;
        let mut declared = false;
        for (j, later) in body.iter().enumerate().skip(i + 1) {
            match later {
                Statement::Assign {dest: next, ..} if next == dest && state < 3 => return false,
                Statement::Eval(Rvalue::Call { callee: Callee::Runtime(op), args })
                    if args.first() == Some(&Operand::Local(*dest)) => {
                    match op {
                        RuntimeFn::SetAttr if state == 0 => {
                            let [_, Operand::Const(Constant::Str(key)), rhs] = args.as_slice() else { return false };
                            if key == "__slots__" {
                                let Some(names) = slots else { return false };
                                if declared || !check_slots(&body[..j], rhs, names) { return false; }
                                declared = true;
                            }
                        }
                        RuntimeFn::FinalizeOrdinaryClass if state == 0 && args.len() == 1 => state = 1,
                        RuntimeFn::InstanceClassCellGuard if state == 1 && args.len() == 1 => state = 2,
                        _ => return false,
                    }
                }
                Statement::SetGlobal { dest: g, value } if *g == global || value == &Operand::Local(*dest) => {
                    if state != 2 || *g != global || value != &Operand::Local(*dest) { return false; }
                    state = 3;
                    last = j + 1;
                }
                _ => {}
            }
        }
        if state != 3 || declared != slots.is_some() { return false; }
        published.push(global);
    }
    published.len() == SITES.len()
}

#[test]
fn frozen_mapping_shape_product_mir() {
    let root = crate::test_temp::Root::new("mapping-original");
    let path = root.join("main.py");
    let data = include_bytes!("mapping_views.in");
    assert_eq!(format!("{:x}", Sha256::digest(data)),
        "42eea4ba93955415ca3941419173a1fb861012e3cbe9de953f22446990b96de1");
    std::fs::write(root.join("coreviews.py"), data).unwrap();
    std::fs::write(&path, "import coreviews\nprint(coreviews.AtlasView)\n").unwrap();
    let mut aot = crate::Session::default();
    assert!(crate::compile_linked_locations(&mut aot, &path, &[], true, None, true).is_err());
    assert!(aot.diagnostics.iter().any(|d| d.code == Some("E0100") &&
        d.message.contains("普通多继承C3")), "{:?}", aot.diagnostics);
    let mut jit = crate::Session::default();
    let (linked, _, _) = crate::compile_linked_locations(&mut jit, &path, &[], false, None, false)
        .unwrap_or_else(|e| panic!("{e:?}: {:?}", jit.diagnostics));
    assert!(linked.external_provider.is_none());
    assert_eq!(linked.modules.len(), 2);
    let (_, module) = linked.modules.iter().find(|(_, m)| m.name == "coreviews").unwrap();
    let blocks = &linked.functions[module.init].body.blocks;
    let mut candidates = blocks.iter().filter(|(_, b)| b.stmts.iter().any(|s| matches!(s,
        Statement::Assign { value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::PrepareOrdinaryMiClass), .. }, .. })));
    let (_, b) = candidates.next().unwrap();
    assert!(candidates.next().is_none());
    assert!(witness(module, &b.stmts), "{:#?}", b.stmts);
    let mut wrong = b.stmts.clone();
    let first = wrong.iter().position(|s| matches!(s,Statement::Eval(Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass), .. }))).unwrap();
    wrong.remove(first);
    assert!(!witness(module, &wrong));
    let mut wrong = b.stmts.clone();
    wrong.insert(first, b.stmts[first].clone());
    assert!(!witness(module, &wrong));
    let mut wrong = b.stmts.clone();
    let mut bases_seen = 0;
    for s in &mut wrong {
        if let Statement::Assign { value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::PrepareOrdinaryMiClass), args }, .. } = s {
            bases_seen += 1;
            if bases_seen == 2 {
                let root_export = module.exports.iter().find(|e| e.name == "Mapping").unwrap();
                args[1] = Operand::Array(vec![Operand::Global(root_export.value)]);
            }
        }
    }
    assert_eq!(bases_seen, 11);
    assert!(!witness(module, &wrong));
    ryupy_mir::source_provenance::require_linked(&linked).unwrap();
    ryupy_codegen_cil::emit_source_assembly(&linked, &ryupy_codegen_cil::EmitOptions {
        assembly_name: "MappingRealFile".into(), entry_source_path: None,
    }).unwrap();
}
