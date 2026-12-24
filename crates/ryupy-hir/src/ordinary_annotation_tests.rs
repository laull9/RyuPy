//! 普通模块注解和既有编译期类型提示分开验收。
use crate::{AssignTarget, ExprKind, Module, ModuleInfo, StmtKind, TypeRef};
use ryupy_base::Diagnostic;

fn lower(source: &str, role: bool) -> (Module, Vec<Diagnostic>) {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("ordinary.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    crate::lower::lower_with_file_role(
        None,
        #[cfg(feature = "native-forward")]
        None,
        &parsed,
        &ModuleInfo {
            name: "__main__".into(),
            file: "ordinary.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        },
        source,
        &[],
        &Default::default(),
        false,
        false,
        role,
        false,
    )
}

fn setup_count(module: &Module) -> usize {
    let body = &module.functions[module.main].body;
    body.root
        .iter()
        .filter(|id| {
            matches!(&body.stmts[**id].kind,
            StmtKind::Assign { target: AssignTarget::ModuleVar(var), value }
            if module.vars[*var].name.as_str()=="__annotations__"
                && matches!(&body.exprs[*value].kind, ExprKind::Dict(items) if items.is_empty()))
        })
        .count()
}

#[test]
fn actual_module_setup_once_even_in_dead_branch_and_no_type_promise() {
    let (module, errors) = lower(
        "if False:
    dormant: int
old=3
old: str
value: int='hi'
",
        true,
    );
    assert!(errors.is_empty(), "{errors:?}");
    assert_eq!(setup_count(&module), 1);
    for name in ["dormant", "old", "value"] {
        let (_, var) = module
            .vars
            .iter()
            .find(|(_, v)| v.name.as_str() == name)
            .unwrap();
        assert!(var.annotation.is_none());
    }
    let (_, metadata) = module
        .vars
        .iter()
        .find(|(_, v)| v.name.as_str() == "__annotations__")
        .unwrap();
    assert!(matches!(metadata.annotation, Some(TypeRef::Runtime)));
}

#[test]
fn no_role_keeps_hint_and_nested_scopes_do_not_setup_module_dictionary() {
    let (module, errors) = lower(
        "value: int=3
",
        false,
    );
    assert!(errors.is_empty(), "{errors:?}");
    assert_eq!(setup_count(&module), 0);
    let (_, var) = module
        .vars
        .iter()
        .find(|(_, v)| v.name.as_str() == "value")
        .unwrap();
    assert!(var.annotation.is_some());
    let (module, errors) = lower(
        "def run():
    value: int=3
    return value
class C:
    item: int=2
",
        true,
    );
    assert!(errors.is_empty(), "{errors:?}");
    assert_eq!(setup_count(&module), 0);
    assert!(
        !module
            .vars
            .iter()
            .any(|(_, v)| v.name.as_str() == "__annotations__")
    );
}
