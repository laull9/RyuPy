//! 使用真实源文件走编译链，证明仅实际站需要独立receipt、真实公开写必须撤销及旧普通owner隔离。
use crate::*;

fn compile(source: &str) -> Program {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("receipt.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (hir, diagnostics) = ryupy_hir::lower_module(
        &parsed,
        &ryupy_hir::ModuleInfo {
            name: "__main__".into(),
            file: "receipt.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        },
        source,
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (mut p, _, diagnostics) = build_program(&hir, &types);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    passes::run_pipeline(&mut p, &passes::default_pipeline()).unwrap();
    validate::validate(&p).unwrap();
    p
}
fn receipts(p: &Program) -> Vec<(FnId, GlobalId, GlobalId, GlobalId)> {
    p.functions
        .iter()
        .filter_map(|(id, f)| {
            let o = f.dynamic_origin?;
            Some((
                id,
                f.function_global?,
                o.source_global?,
                o.source_proof_global?,
            ))
        })
        .collect()
}
fn rejected(p: &Program) {
    assert!(
        validate::validate(p)
            .unwrap_err()
            .iter()
            .any(|e| e.contains("receipt"))
    );
}
const DIRECT: &str = include_str!("../../../tests/validation/native_source_generator/billing.py");
#[test]
fn receipt_only_for_actual_generated_callable_and_independent_owner() {
    let p = compile(DIRECT);
    let r = receipts(&p);
    assert_eq!(r.len(), 1);
    let (id, public, private, proof) = r[0];
    assert_eq!(p.functions[id].name, "build_invoice");
    assert_ne!(public, private);
    assert_ne!(private, proof);
    assert_ne!(public, proof);
    let entry = &p.functions[p.entry];
    let bb = &entry.body.blocks[entry.body.entry];
    assert_eq!(
        bb.stmts.first(),
        Some(&Statement::SetGlobal {
            dest: proof,
            value: Operand::Const(Constant::Null)
        })
    );
    assert!(entry.body.blocks.iter().any(|(_,b)|b.stmts.windows(3).any(|s|matches!(s,[
        Statement::SetGlobal{dest:a,value:x},Statement::SetGlobal{dest:b,value:y},Statement::SetGlobal{dest:c,value:z}
    ] if *a==private&&*b==public&&*c==proof&&x==y&&y==z))));
}
#[test]
fn missing_reset_nondefinition_public_write_and_public_origin_forgery_are_rejected() {
    let mut p = compile(DIRECT);
    let (_, _, _, proof) = receipts(&p)[0];
    let entry = p.entry;
    let bb = p.functions[entry].body.entry;
    let root = &mut p.functions[entry].body.blocks[bb].stmts;
    let reset=root.iter().position(|s|matches!(s,Statement::SetGlobal{dest,value:Operand::Const(Constant::Null)} if *dest==proof)).unwrap();
    root.remove(reset);
    rejected(&p);
    let mut p = compile(DIRECT);
    let (_, public, _, proof) = receipts(&p)[0];
    for (_, b) in p.functions[entry].body.blocks.iter_mut() {
        if let Some((i, value)) = b.stmts.iter().enumerate().find_map(|(i, s)| match s {
            Statement::SetGlobal {
                dest,
                value: Operand::Local(v),
            } if *dest == proof => Some((i, *v)),
            _ => None,
        }) {
            b.stmts.insert(
                i + 1,
                Statement::SetGlobal {
                    dest: public,
                    value: Operand::Local(value),
                },
            );
        }
    }
    rejected(&p);
    let mut p = compile(DIRECT);
    let (id, _, private, proof) = receipts(&p)[0];
    for (fid, f) in p.functions.iter_mut() {
        if fid == id {
            continue;
        }
        for (_, b) in f.body.blocks.iter_mut() {
            for s in &mut b.stmts {
                if let Statement::Assign {
                    value: Rvalue::Use(Operand::Global(field)),
                    ..
                } = s
                    && *field == proof
                {
                    *field = private;
                }
            }
        }
    }
    rejected(&p);
}
#[cfg(feature = "native-source-companion")]
#[test]
fn companion_only_wrapper_and_builder_receipts_not_ordinary_observers() {
    let p = compile(include_str!(
        "../../../tests/validation/native_source_companion/billing.py"
    ));
    let r = receipts(&p);
    let mut names: Vec<_> = r
        .iter()
        .map(|(id, _, _, _)| p.functions[*id].name.as_str())
        .collect();
    names.sort_unstable();
    assert_eq!(names, ["bridge", "build_invoice"]);
}

#[test]
fn receipt_snapshot_cannot_escape_or_reissue_from_a_forged_public_object() {
    let mut p = compile(DIRECT);
    let (_, _, _, proof) = receipts(&p)[0];
    for (_, f) in p.functions.iter_mut() {
        for (_, b) in f.body.blocks.iter_mut() {
            if let Some((i, local)) = b.stmts.iter().enumerate().find_map(|(i, s)| match s {
                Statement::Assign {
                    dest,
                    value: Rvalue::Use(Operand::Global(g)),
                } if *g == proof => Some((i, *dest)),
                _ => None,
            }) {
                b.stmts
                    .insert(i + 1, Statement::Eval(Rvalue::Use(Operand::Local(local))));
            }
        }
    }
    rejected(&p);

    let mut p = compile(DIRECT);
    let (owner, public, private, proof) = receipts(&p)[0];
    let other = p
        .functions
        .iter()
        .find_map(|(id, f)| (id != owner && f.function_global.is_some()).then_some(id))
        .unwrap();
    let entry = p.entry;
    for (_, b) in p.functions[entry].body.blocks.iter_mut() {
        if let Some((i, local)) = b.stmts.iter().enumerate().find_map(|(i, s)| match s {
            Statement::SetGlobal {
                dest,
                value: Operand::Local(local),
            } if *dest == proof => Some((i, *local)),
            _ => None,
        }) {
            assert!(matches!(&b.stmts[i-1],Statement::SetGlobal{dest,..} if *dest==public));
            assert!(matches!(&b.stmts[i-2],Statement::SetGlobal{dest,..} if *dest==private));
            let mut changed = false;
            for s in &mut b.stmts[..i - 2] {
                if let Statement::Assign {
                    dest,
                    value: Rvalue::MakeFunction { func, .. },
                } = s
                    && *dest == local
                {
                    *func = other;
                    changed = true;
                }
            }
            assert!(changed);
        }
    }
    rejected(&p);
}
