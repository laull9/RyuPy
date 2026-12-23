//! 以真实HIR来源而不是源文本名字验证有限abstract事实，变异负例必须失去证明。
use super::*;

fn proof(source: &str) -> Option<String> {
    proof_in("__main__", source)
}

fn proof_in(module_name: &str, source: &str) -> Option<String> {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("sourcegen.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (module, diagnostics) = ryupy_hir::lower_module(
        &parsed,
        &ryupy_hir::ModuleInfo {
            name: module_name.into(),
            file: "sourcegen.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        },
        source,
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (caller, fun) = module
        .functions
        .iter()
        .find(|(_, f)| f.name.as_str() == "issue")?;
    for (_, expr) in fun.body.exprs.iter() {
        if let ExprKind::Call { callee, args } = &expr.kind
            && matches!(
                fun.body.exprs[*callee].kind,
                ExprKind::Builtin(ryupy_hir::Builtin::Dynamic("@compile-generator-candidate"))
            )
            && let [_, CallArg::Positional(source), ..] = args.as_slice()
        {
            return prove(&module, caller, *source).map(|p| p.text);
        }
    }
    None
}

#[test]
fn actual_two_generator_shapes() {
    let billing = include_str!("../../../tests/validation/native_source_generator/billing.py");
    let telemetry = include_str!("../../../tests/validation/native_source_generator/telemetry.py");
    assert_eq!(
        proof(billing).as_deref(),
        Some(
            "def invoice(units):\n    total = base\n    total += units * 2\n    total += units * 3\n    total += units * 5\n    return total"
        )
    );
    assert_eq!(
        proof(telemetry).as_deref(),
        Some(
            "def project(record):\n    return (record['temperature'] * scale, record['pressure'] * scale, record['rpm'] * scale)"
        )
    );
}

#[test]
fn unknown_alias_escape_dynamic_parameter_and_other_loop_rejected() {
    for body in [
        "    out=[]\n    alias=out\n    alias.append(x)\n    return ''.join(out)",
        "    out=[]\n    unknown(out)\n    return ''.join(out)",
        "    out=[]\n    for y in external:\n        out.append(y)\n    return ''.join(out)",
        "    return external",
        "    return f'{x!r}'",
    ] {
        let source = format!(
            "def generate(x):\n{body}\ndef issue(factory):\n    return factory(generate('x'), 'f.py', 'exec')\n"
        );
        assert_eq!(proof(&source), None, "{source}");
    }
    assert_eq!(
        proof(
            "def generate(x):\n    return x\ndef issue(factory, value):\n    return factory(generate(value), 'f.py', 'exec')\n"
        ),
        None
    );
}

#[test]
fn ordinary_imported_module_never_gets_entry_source_proof() {
    let source = include_str!("../../../tests/validation/native_source_generator/billing.py");
    assert_eq!(proof_in("billing_import", source), None);
}
