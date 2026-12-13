//! 延迟注解的HIR边界：字符串元数据与作用域/类型提示分离，不执行未知类型表达式。
use crate::*;
fn lower(source: &str) -> (Module, Vec<ryupy_base::Diagnostic>) {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("future.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty());
    lower_module(&parsed, &ModuleInfo::default(), source)
}
#[test]
fn future_unknown_names_do_not_resolve_or_capture() {
    let (module, diagnostics) = lower(
        "from __future__ import annotations\ndef outer():\n    Unknown: int\n    def inner(value: Unknown) -> Missing:\n        return value\n    return inner\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (_, inner) = module
        .functions
        .iter()
        .find(|(_, f)| f.name.as_str() == "inner")
        .unwrap();
    assert!(inner.closure.free.is_empty());
    assert_eq!(inner.params[0].annotation, Some(TypeRef::Runtime));
    assert_eq!(inner.ret, Some(TypeRef::Runtime));
    assert_eq!(inner.annotation_values.len(), 2);
}
#[test]
fn future_complex_annotation_remains_explicitly_rejected() {
    let (_, diagnostics) =
        lower("from __future__ import annotations\ndef f(value: unknown()):\n    pass\n");
    assert!(diagnostics.iter().any(|d| d.code == Some("E0100")));
    assert!(!diagnostics.iter().any(|d| d.code == Some("E0106")));
}
#[test]
fn module_setup_scans_dead_branches_but_excludes_local_annotations() {
    let (module, diagnostics) = lower(
        "from __future__ import annotations\nif False:\n    value: Missing\nprint(__annotations__)\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    assert!(
        module
            .vars
            .iter()
            .any(|(_, v)| v.name.as_str() == "__annotations__")
    );
    let (module, diagnostics) =
        lower("from __future__ import annotations\ndef f():\n    local: missing()\n    return 1\n");
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    assert!(
        !module
            .vars
            .iter()
            .any(|(_, v)| v.name.as_str() == "__annotations__")
    );
}

fn ordinary_info() -> ModuleInfo {
    ModuleInfo {
        name: "subject".into(),
        file: "subject.py".into(),
        instance_globals: true,
        instance_capabilities: ryupy_base::InstanceCapabilities {
            ordinary_name_handlers: true,
            relative_from_import: true,
            ..Default::default()
        },
        ..Default::default()
    }
}

fn parse_local(source: &str) -> ryupy_syntax::ParsedModule {
    let mut db = ryupy_base::SourceDb::default();
    let (parsed, errors) = ryupy_syntax::parse(db.add("subject.py", source), source);
    assert!(errors.is_empty(), "{errors:?}");
    parsed
}

#[test]
fn ordinary_annotation_does_not_evaluate_or_constrain_a_local() {
    for prefix in ["", "from __future__ import annotations\n"] {
        let source =
            format!("{prefix}def f(arg):\n    x: int = arg()\n    y: Missing()\n    return x, y\n");
        let parsed = parse_local(&source);
        let (module, diagnostics) = lower_module(&parsed, &ordinary_info(), &source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        assert!(validate_instance_aot(&parsed).is_empty());
        let (_, f) = module
            .functions
            .iter()
            .find(|(_, f)| f.name.as_str() == "f")
            .unwrap();
        assert!(f.annotation_values.is_empty());
        assert_eq!(f.body.root.len(), 2);
        assert_eq!(
            f.body
                .locals
                .iter()
                .filter(|(_, l)| matches!(l.name.as_str(), "x" | "y")
                    && l.annotation == Some(TypeRef::Runtime))
                .count(),
            2
        );
        assert!(
            !module
                .vars
                .iter()
                .any(|(_, v)| matches!(v.name.as_str(), "Missing" | "__annotations__" | "x" | "y"))
        );
    }
}

#[test]
fn ordinary_annotation_reserves_the_cell_but_never_reads_the_annotation() {
    let source = "x = 99\ndef outer(alias):\n    x: alias\n    def inner():\n        return x\n    return inner\n";
    let parsed = parse_local(source);
    let (module, diagnostics) = lower_module(&parsed, &ordinary_info(), source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let function = |name: &str| {
        module
            .functions
            .iter()
            .find(|(_, f)| f.name.as_str() == name)
            .unwrap()
            .1
    };
    assert_eq!(function("outer").closure.cells, [Name::from("x")]);
    assert_eq!(function("inner").closure.free, [Name::from("x")]);
    assert!(
        validate_instance_aot(&parsed)
            .iter()
            .any(|d| d.message.contains("嵌套 def"))
    );
}

#[test]
fn ordinary_annotation_does_not_change_automatic_or_namespace_roles() {
    let source = "def f():\n    x: Missing = 1\n    return x\n";
    let parsed = parse_local(source);
    let info = ordinary_info();
    assert!(!instance_ast_supported(&parsed, info.instance_capabilities));
    assert!(!instance_ast_supported(&parsed, Default::default()));
    for mutate in 0..6 {
        let mut info = info.clone();
        match mutate {
            0 => info.instance_capabilities.direct_globals = true,
            1 => info.instance_capabilities.package_globals = true,
            2 => info.instance_capabilities.entry_namespace = true,
            3 => info.foreign_class_construction = true,
            4 => info.introspection_profile = true,
            _ => info.instance_capabilities.ordinary_name_handlers = false,
        }
        assert!(!lower_module(&parsed, &info, source).1.is_empty());
    }
    assert!(!validate_instance_aot_direct_globals(&parsed, true).is_empty());
    assert!(!validate_instance_aot_inspect_profile(&parsed, false).is_empty());
}

#[test]
fn ordinary_annotation_rejects_nonlocals_and_unsupported_targets() {
    for source in [
        "def f(x):\n    x.y: int = 3\n",
        "def f(x):\n    x[0]: int\n",
        "def f():\n    (x): int = 4\n",
        "x: int = 1\ndef f(): pass\n",
        "class C:\n    x: int = 1\ndef f(): pass\n",
        "def f():\n    global x\n    x: int = 1\n",
        "def f():\n    x: int\n    global x\n",
        "def outer(x):\n    def inner():\n        nonlocal x\n        x: int = 1\n",
        "def outer(x):\n    def inner():\n        x: int\n        nonlocal x\n",
        "def f():\n    x: int\n    del x\n",
        "def f():\n    x: (name := 2)\n",
        "from __future__ import annotations\ny = 99\ndef f():\n    x: ((y := i) for i in (1,))\n    return y\n",
        "from __future__ import annotations\ndef f():\n    x: (lambda: (y := 1))\n",
        "def f():\n    x: (yield 1)\n",
        "def f():\n    x: int = 2\n    yield x\n",
        "def f():\n    if False:\n        x: globals()\n",
    ] {
        let parsed = parse_local(source);
        let (_, d) = lower_module(&parsed, &ordinary_info(), source);
        assert!(d.iter().any(|d| d.code == Some("E0100")), "{source}");
        assert!(!validate_instance_aot(&parsed).is_empty(), "{source}");
    }
}
