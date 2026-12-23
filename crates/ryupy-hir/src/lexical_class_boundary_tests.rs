//! 新域的结构边界在编译期拒绝，不执行一半或回放旧顶层路径。
fn diagnostics(source: &str) -> Vec<ryupy_base::Diagnostic> {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("boundary.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    crate::lower_module(&parsed, &crate::ModuleInfo::default(), source).1
}
#[test]
fn lexical_class_structural_boundaries_are_explicit_diagnostics() {
    for source in [
        "def make():\n    class C(metaclass=M): pass\n",
        "def make():\n    class C(A, B, metaclass=M): pass\n",
        "def make():\n    class C(*bases): pass\n",
        "def make():\n    yield 1\n    class C: pass\n",
        "async def make():\n    class C: pass\n",
        "def make():\n    class C:\n        global x\n",
        "def make():\n    class C:\n        import math\n",
        "def make():\n    class C:\n        raise ValueError()\n",
    ] {
        assert!(
            diagnostics(source).iter().any(|d| d.code == Some("E0100")),
            "{source}"
        );
    }
    // 当前真实parser入口固定3.11；沿既有class_cell_generic_scope_guard惯例，
    // 分开证明版本拒绝与HIR泛型边界，不能把前者冒充后者或改变生产target。
    let source = "def make():\n    class C[T]: pass\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("generic_boundary.py", source);
    let (parsed, parse_diagnostics) = ryupy_syntax::parse(file, source);
    assert_eq!(parse_diagnostics.len(), 1, "{parse_diagnostics:?}");
    assert_eq!(parse_diagnostics[0].code, Some("E0002"));
    // 版本诊断不等于损坏语法：确认完整def/class/type-params/pass节点仍在。
    let [ryupy_syntax::ast::Stmt::FunctionDef(function)] = parsed.module.body.as_slice() else {
        panic!("预期完整函数AST");
    };
    assert_eq!(function.name.as_str(), "make");
    let [ryupy_syntax::ast::Stmt::ClassDef(class)] = function.body.as_slice() else {
        panic!("预期完整类AST");
    };
    assert_eq!(class.name.as_str(), "C");
    assert!(class.type_params.is_some());
    assert!(matches!(
        class.body.as_slice(),
        [ryupy_syntax::ast::Stmt::Pass(_)]
    ));
    let (_, hir_diagnostics) = crate::lower_module(&parsed, &crate::ModuleInfo::default(), source);
    assert!(
        hir_diagnostics.iter().any(|d| d.code == Some("E0100")
            && d.message == "定义位置类暂不支持类关键字、星基类或类型参数"),
        "{hir_diagnostics:?}"
    );
}
#[test]
fn legacy_outer_cell_boundary_survives_class_if_merge_without_rejecting_methods() {
    let source = "class Outer:\n    if flag:\n        value = 1\n    else:\n        value = 2\n    class Inner:\n        value = __class__\n";
    assert!(
        diagnostics(source)
            .iter()
            .any(|d| d.message.contains("默认顶层旧类到嵌套类体的外层__class__"))
    );
    let source = "def make():\n    class Outer:\n        class Inner:\n            def read(self): return __class__\n    return Outer\n";
    assert!(
        !diagnostics(source)
            .iter()
            .any(|d| d.message.contains("默认顶层旧类到嵌套类体"))
    );
}

#[test]
fn lexical_multiple_bases_keep_definition_owner_and_every_expression() {
    let source = "def make(left, right):\n    class C(left(), right()):\n        def owner(self): return __class__\n    return C\n";
    for instance in [false, true] {
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, _) = ryupy_syntax::parse(db.add("nested_mi.py", source), source);
        let (module, diagnostics) = crate::lower_module(
            &parsed,
            &crate::ModuleInfo {
                instance_globals: instance,
                ..Default::default()
            },
            source,
        );
        if instance {
            assert!(
                diagnostics
                    .iter()
                    .any(|d| d.message.contains("Instance尚未支持"))
            );
            continue;
        }
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let class = module
            .classes
            .iter()
            .find(|(_, c)| c.name.as_str() == "C")
            .unwrap()
            .1;
        let definition = class.lexical.as_ref().unwrap();
        let owner = definition.owner.unwrap();
        assert_eq!(module.functions[owner].name.as_str(), "make");
        let bases = class.ordinary_mi_bases.as_ref().unwrap();
        assert_eq!(bases.len(), 2);
        assert!(class.base.is_none());
        assert!(class.decorated_binding.is_none(), "词法定义不借模块公开槽");
        assert!(
            module.functions[owner].body.exprs[bases[0]].range.start()
                < module.functions[owner].body.exprs[bases[1]].range.start()
        );
        assert!(class.has_class_cell);
    }
}

#[test]
fn generator_record_requires_local_non_suspending_annotation_only_body() {
    let source = "def make(T):\n    yield 1\n    @decorate\n    class C:\n        x: ...\n        y: T\n    yield C\n";
    assert!(diagnostics(source).is_empty());
    for changed in [
        source.replace("def make", "async def make"),
        source.replace("yield 1", "global C\n    yield 1"),
        source.replace("class C:", "class C(object):"),
        source.replace("@decorate", "@decorate()"),
        source.replace("@decorate", "@outer\n    @decorate"),
        source.replace("@decorate\n    ", ""),
        source.replace("x: ...", "x: int = 1"),
        source.replace("x: ...", "x: f()"),
        source.replace("x: ...", "x = 1"),
        source.replace("x: ...", "def f(self): return __class__"),
        source.replace("x: ...", "__slots__: ..."),
        format!(
            "def outer():\n    C = 1\n    {}",
            source
                .replace("yield 1", "nonlocal C\n    yield 1")
                .trim_end()
                .replace('\n', "\n    ")
        ),
    ] {
        assert!(
            diagnostics(&changed)
                .iter()
                .any(|d| d.code == Some("E0100")),
            "{changed}"
        );
    }
}

#[test]
fn typed_generator_record_requires_an_unambiguous_adjacent_local_import() {
    let source = "def gen():\n    yield 0\n    from typing import Any, NamedTuple as Base\n    class T(Base):\n        field: Any\n    yield T\n";
    assert!(diagnostics(source).is_empty(), "{:?}", diagnostics(source));
    for negative in [
        source.replace("typing", "other"),
        source.replace("NamedTuple as Base", "NamedTuple as Base, Any as Base"),
        source.replace("class T", "Base = object\n    class T"),
        source.replace("class T", "@other\n    class T"),
        source.replace("class T(Base)", "class T(Base, object)"),
        source.replace("class T(Base)", "class T(object)"),
        source.replace("field: Any", "field: Any = 1"),
        source.replace("field: Any", "field: call()"),
        source.replace("field: Any", "def f(self): pass"),
        source.replace("yield 0", "global T\n    yield 0"),
        source.replace("yield 0", "global Base\n    yield 0"),
        source.replace("def gen()", "async def gen()"),
        format!("from __future__ import annotations\n{source}"),
    ] {
        assert!(
            diagnostics(&negative)
                .iter()
                .any(|d| d.code == Some("E0100")),
            "{negative}"
        );
    }
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("boundary.py", source);
    let (parsed, _) = ryupy_syntax::parse(file, source);
    for info in [
        crate::ModuleInfo {
            instance_globals: true,
            ..Default::default()
        },
        crate::ModuleInfo {
            foreign_class_construction: true,
            ..Default::default()
        },
        crate::ModuleInfo {
            instance_capabilities: crate::provider_namespace_capabilities(),
            ..Default::default()
        },
    ] {
        let (_, errors) = crate::lower_module(&parsed, &info, source);
        assert!(errors.iter().any(|d| d.code == Some("E0100")), "{errors:?}");
    }
}
