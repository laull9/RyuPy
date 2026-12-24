// Test-only: actual lowering does not sign explicit integer layout in other contexts.
use crate::*;

#[test]
fn scalar_context_selector_no_cross_authority() {
    let source = "class Scalar(int):\n    pass\n";
    for (label, info) in [
        ("ordinary", ModuleInfo::default()),
        ("instance", ModuleInfo { instance_globals: true, ..Default::default() }),
        ("foreign", ModuleInfo { foreign_class_construction: true, ..Default::default() }),
        ("provider", ModuleInfo { instance_capabilities: ryupy_base::InstanceCapabilities { provider_namespace: true, ..Default::default() }, ..Default::default() }),
    ] {
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, errors) = ryupy_syntax::parse(db.add("scalar_context.py", source), source);
        assert!(errors.is_empty());
        let (hir, diagnostics) = lower_module(&parsed, &info, source);
        let signed = hir.classes.iter().filter(|(_,c)| c.int_subclass).count();
        println!("SCALAR_CONTEXT_RECEIPT {label} signed={signed} diagnostics={diagnostics:?}");
        assert_eq!(signed, if label=="ordinary" { 1 } else { 0 });
    }
}
