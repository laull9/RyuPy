//! 对实际源码生成的私有CFG与真正绑定槽做变异检查，不以名称或辅助报告充当运行证据。
use crate::*;

fn compile(source: &str) -> Program {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("source_companion.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (hir, diagnostics) = ryupy_hir::lower_module(
        &parsed,
        &ryupy_hir::ModuleInfo {
            name: "__main__".into(),
            file: "source_companion.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        },
        source,
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (mut program, _, diagnostics) = build_program(&hir, &types);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
    validate::validate(&program).unwrap();
    program
}
fn variants(p: &Program) -> Vec<FnId> {
    p.functions
        .iter()
        .filter_map(|(id, f)| {
            matches!(f.core, FunctionCore::SourceProofCompanion { .. }).then_some(id)
        })
        .collect()
}
fn rejected(p: &Program) {
    assert!(
        validate::validate(p)
            .unwrap_err()
            .iter()
            .any(|e| e.contains("伴生"))
    );
}
#[test]
fn actual_closed_edges_and_unknown_dynamic_candidates() {
    for source in [
        include_str!("../../../tests/validation/native_source_companion/billing.py"),
        include_str!("../../../tests/validation/native_source_companion/telemetry.py"),
    ] {
        let mut p = compile(source);
        let ids = variants(&p);
        assert_eq!(ids.len(), 1);
        let id = ids[0];
        let f = &mut p.functions[id];
        let FunctionCore::SourceProofCompanion {
            actual_generator,
            origin_generator,
            ..
        } = &mut f.core
        else {
            unreachable!()
        };
        std::mem::swap(actual_generator, origin_generator);
        rejected(&p);
    }
    let p = compile(include_str!(
        "../../../tests/validation/native_source_companion/limits.py"
    ));
    assert!(variants(&p).is_empty());
}
#[test]
fn actual_guard_cannot_be_replaced_with_true() {
    let mut p = compile(include_str!(
        "../../../tests/validation/native_source_companion/billing.py"
    ));
    let id = variants(&p)[0];
    let FunctionCore::SourceProofCompanion { caller, .. } = p.functions[id].core else {
        unreachable!()
    };
    for (_, b) in p.functions[caller].body.blocks.iter_mut() {
        for s in &mut b.stmts {
            if let Statement::Assign { value, .. } = s
                && matches!(value,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}
                   if matches!(args.first(),Some(Operand::Const(Constant::Str(op))) if op=="@source-companion-guard"))
            {
                *value = Rvalue::Use(Operand::Const(Constant::Bool(true)));
            }
        }
    }
    rejected(&p);
}
