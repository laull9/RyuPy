//! 类体条件分支保留range身份、源序命名空间和语法级注解初始化。
use crate::*;
fn lower(source: &str) -> (Module, Vec<ryupy_base::Diagnostic>) {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("class_if.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty());
    lower_module_with_native_exceptions(
        &parsed,
        &ModuleInfo::default(),
        source,
        &["typing", "enum", "dataclasses"],
    )
}
#[test]
fn conditional_methods_have_distinct_ranges_and_defaults_keep_class_lookup() {
    let (module, diagnostics) = lower(
        "value=7\nclass C:\n    if True:\n        value=8\n        def method(self, x=value):\n            return x\n    else:\n        def method(self, x=value):\n            return x\n    after=value\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let methods: Vec<_> = module
        .functions
        .iter()
        .filter(|(_, function)| function.name.as_str() == "method")
        .collect();
    assert_eq!(methods.len(), 2);
    assert_ne!(methods[0].1.range, methods[1].1.range);
    assert!(module.functions.iter().any(|(_, function)| {
        function
            .body
            .exprs
            .iter()
            .any(|(_, expr)| matches!(expr.kind, ExprKind::ClassLookup { .. }))
    }));
}
#[test]
fn unexecuted_annotations_initialize_namespace_and_special_classes_stay_explicit() {
    let (module, diagnostics) =
        lower("class C:\n    before=__annotations__\n    if False:\n        absent: Unknown\n");
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    assert!(module.classes.iter().next().unwrap().1.has_annotations);
    for source in [
        "from dataclasses import dataclass\n@dataclass\nclass C:\n    if True:\n        field:int\n",
        "from enum import Enum\nclass C(Enum):\n    if True:\n        FIELD=1\n",
        "from typing import TypedDict\nclass C(TypedDict):\n    if True:\n        field:int\n",
    ] {
        let (_, diagnostics) = lower(source);
        assert!(
            diagnostics
                .iter()
                .any(|diagnostic| diagnostic.code == Some("E0100")),
            "{diagnostics:?}"
        );
    }
}

#[test]
fn parenthesized_annotations_evaluate_without_declaring_fields() {
    let (module, diagnostics) = lower(
        "def annotation():\n    return int\nclass C:\n    if True:\n        (absent): annotation()\n        (assigned): annotation() = 3\nclass D:\n    (field): annotation() = 4\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    for (_, class) in module.classes.iter() {
        assert!(class.has_annotations);
        assert!(class.declared_fields.is_empty());
        assert!(class.fields.is_empty());
    }
    let class = module.classes.iter().next().unwrap().1;
    let ClassItemKind::If { body, .. } = &class.body[0].kind else {
        panic!("应保留类条件")
    };
    assert!(matches!(body[0].kind, ClassItemKind::Expr(_)));
    assert!(matches!(body[1].kind, ClassItemKind::Attr { .. }));
    assert!(matches!(body[2].kind, ClassItemKind::Expr(_)));
}

#[test]
fn runtime_metadata_reads_are_class_local_without_synthetic_attr_writes() {
    let (module, diagnostics) = lower(
        "from typing import IO\nclass C:\n    module=__module__\n    qualified=__qualname__\nclass D(IO):\n    module=__module__\n    qualified=__qualname__\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    for (_, class) in module.classes.iter() {
        assert_eq!(class.body.len(), 2);
        for item in &class.body {
            let ClassItemKind::Attr { name, value } = &item.kind else {
                panic!("expected attribute")
            };
            let expected = if name.as_str() == "module" {
                "__module__"
            } else {
                "__qualname__"
            };
            assert!(
                matches!(&module.functions[module.main].body.exprs[*value].kind,
                ExprKind::ClassLocal(actual) if actual.as_str() == expected)
            );
        }
    }
}

#[test]
fn only_outer_first_string_is_doc_and_later_override_keeps_order() {
    let (module, diagnostics) = lower(
        "class C:\n    'first'\n    seen=__doc__\n    if True:\n        'branch'\n        x=1\n    'later'\n    __doc__='override'\nclass D:\n    if True:\n        'not doc'\n        x=1\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let classes: Vec<_> = module.classes.iter().map(|(_, class)| class).collect();
    let docs: Vec<_> = classes[0]
        .body
        .iter()
        .enumerate()
        .filter_map(|(index, item)| {
            matches!(&item.kind, ClassItemKind::Attr { name, .. } if name.as_str() == "__doc__")
                .then_some(index)
        })
        .collect();
    assert_eq!(docs, [0, 3]);
    assert_eq!(classes[0].body.len(), 4);
    let ClassItemKind::If { body, .. } = &classes[0].body[2].kind else {
        panic!("expected if")
    };
    assert_eq!(body.len(), 1);
    assert_eq!(classes[1].body.len(), 1);
    let ClassItemKind::If { body, .. } = &classes[1].body[0].kind else {
        panic!("expected if")
    };
    assert_eq!(body.len(), 1);
}

#[test]
fn typed_dict_doc_keeps_special_expression_protocol() {
    let (module, diagnostics) = lower(
        "from typing import TypedDict\nclass C(TypedDict):\n    'typed dict doc'\n    x: int\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let class = module.classes.iter().next().unwrap().1;
    assert!(matches!(class.base, Some(ClassBase::TypedDict { .. })));
    assert!(matches!(class.body[0].kind, ClassItemKind::Expr(_)));
}

#[test]
fn doc_copy_uses_current_namespace_not_bound_attributes() {
    let source =
        "class C:\n    def a(self): pass\n    def b(self): pass\n    b.__doc__ = a.__doc__\n";
    let (module, errors) = lower(source);
    assert!(errors.is_empty(), "{errors:?}");
    let cls = module.classes.iter().next().unwrap().1;
    assert!(cls.decorated_binding.is_some());
    let ClassItemKind::StoreDoc { target, value } = cls.body[2].kind else {
        panic!("文档复制必须保留在方法定义之后");
    };
    let exprs = &module.functions[module.main].body.exprs;
    assert!(matches!(&exprs[target].kind, ExprKind::ClassLocal(name) if name.as_str() == "b"));
    let ExprKind::Attribute { base, ref name } = exprs[value].kind else {
        panic!("必须在运行时读取源文档");
    };
    assert_eq!(name.as_str(), "__doc__");
    assert!(matches!(&exprs[base].kind, ExprKind::ClassLocal(name) if name.as_str() == "a"));
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("negative.py", source);
    let (parsed, _) = ryupy_syntax::parse(file, source);
    for info in [
        ModuleInfo {
            instance_globals: true,
            ..Default::default()
        },
        ModuleInfo {
            foreign_class_construction: true,
            ..Default::default()
        },
    ] {
        let (_, errors) = lower_module(&parsed, &info, source);
        assert!(
            errors
                .iter()
                .any(|d| d.message.contains("只支持给类属性名字赋值")),
            "{errors:?}"
        );
    }
}

#[test]
fn doc_copy_rejects_unknown_receivers_other_stores_and_special_classes() {
    for source in [
        "a=1\nclass C:\n    b=2\n    b.__doc__=a.__doc__\n",
        "class B:\n    b=1\nclass C(B):\n    a=2\n    b.__doc__=a.__doc__\n",
        "class C:\n    a=1\n    if True:\n        b=2\n    b.__doc__=a.__doc__\n",
        "class C:\n    a=1\n    b=2\n    b.other=a.__doc__\n",
        "class C:\n    b=2\n    b.__doc__='literal'\n",
        "class C:\n    a=1\n    b=2\n    b().__doc__=a.__doc__\n",
        "class C:\n    a=1\n    b=2\n    b.__doc__=a.__name__\n",
        "from dataclasses import dataclass\n@dataclass\nclass C:\n    a=1\n    b=2\n    b.__doc__=a.__doc__\n",
    ] {
        let (_, errors) = lower(source);
        assert!(
            errors
                .iter()
                .any(|d| d.message.contains("只支持给类属性名字赋值")),
            "{source}: {errors:?}"
        );
    }
}

#[test]
fn ordinary_namespace_imports_bind_only_class_names_and_defer_publication() {
    let source = "fallback=7\nclass C:\n    import math as direct\n    if True:\n        import pkg.child, math as fallback\n    value=fallback\n    def method(self):\n        return fallback\nclass D:\n    x=1\n";
    let (module, diagnostics) = lower(source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let cls = module
        .classes
        .iter()
        .find(|(_, c)| c.name.as_str() == "C")
        .unwrap()
        .1;
    assert!(cls.decorated_binding.is_some());
    assert!(
        matches!(&cls.body[0].kind, ClassItemKind::NamespaceImport { module, name, bind_root:false, line:3 } if module=="math" && name.as_str()=="direct")
    );
    let ClassItemKind::If { body, .. } = &cls.body[1].kind else {
        panic!("expected if")
    };
    assert!(
        matches!(&body[0].kind, ClassItemKind::NamespaceImport { module,name,bind_root:true,.. } if module=="pkg.child" && name.as_str()=="pkg")
    );
    assert!(
        matches!(&body[1].kind, ClassItemKind::NamespaceImport { module,name,bind_root:false,.. } if module=="math" && name.as_str()=="fallback")
    );
    let ClassItemKind::Attr { value, .. } = &cls.body[2].kind else {
        panic!("expected read")
    };
    assert!(
        matches!(&module.functions[module.main].body.exprs[*value].kind, ExprKind::ClassLookup {name,..} if name.as_str()=="fallback")
    );
    assert!(
        module
            .vars
            .iter()
            .all(|(_, var)| !matches!(var.name.as_str(), "direct" | "pkg"))
    );
    assert!(
        module
            .classes
            .iter()
            .find(|(_, c)| c.name.as_str() == "D")
            .unwrap()
            .1
            .decorated_binding
            .is_none()
    );
}

#[test]
fn class_local_import_rejects_other_scope_or_layout_contracts() {
    for source in [
        "class C:\n    from math import sqrt\n",
        "class B: pass\nclass C(B):\n    import math\n",
        "def decorate(cls): return cls\n@decorate\nclass C:\n    import math\n",
        "def make():\n    class C:\n        import math\n    return C\n",
        "class C:\n    import math as __private\n",
    ] {
        let (_, diagnostics) = lower(source);
        assert!(!diagnostics.is_empty(), "{source}");
    }
    let source = "class C:\n    import math\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("guard.py", source);
    let (parsed, _) = ryupy_syntax::parse(file, source);
    for info in [
        ModuleInfo {
            instance_globals: true,
            ..Default::default()
        },
        ModuleInfo {
            foreign_class_construction: true,
            ..Default::default()
        },
    ] {
        let (_, diagnostics) = lower_module(&parsed, &info, source);
        assert!(!diagnostics.is_empty(), "{info:?}");
    }
}

#[test]
fn ordinary_class_generator_keeps_outer_iter_and_inner_module_scope() {
    let source = "factor=7\nclass Owner:\n    factor=999\n    source=(1,2)\n    result=(*tuple(x+factor for x in source if x>0),source)\nclass Plain:\n    x=1\n";
    let (module, diagnostics) = lower(source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let cls = module
        .classes
        .iter()
        .find(|(_, c)| c.name.as_str() == "Owner")
        .unwrap()
        .1;
    assert!(cls.decorated_binding.is_some());
    assert!(
        matches!(&cls.body[2].kind,ClassItemKind::GeneratorAttr{name,..} if name.as_str()=="result")
    );
    assert!(
        module
            .classes
            .iter()
            .find(|(_, c)| c.name.as_str() == "Plain")
            .unwrap()
            .1
            .decorated_binding
            .is_none()
    );
    let generated: Vec<_> = module
        .functions
        .iter()
        .filter(|(_, f)| f.is_comprehension && f.is_generator)
        .collect();
    assert_eq!(generated.len(), 1);
    let (id, func) = generated[0];
    assert_eq!(func.params.len(), 1);
    assert!(
        func.closure.free.is_empty()
            && func.closure.cells.is_empty()
            && func.closure.class_cell.is_none()
    );
    assert!(func.body.exprs.iter().any(|(_,expr)|matches!(expr.kind, ExprKind::ModuleVar(var) if module.vars[var].name.as_str()=="factor")));
    assert!(func.body.exprs.iter().all(|(_, expr)| !matches!(
        expr.kind,
        ExprKind::ClassLocal(_) | ExprKind::ClassLookup { .. }
    )));
    let outer = &module.functions[module.main].body.exprs;
    assert!(outer.iter().any(
        |(_, expr)| matches!(&expr.kind,ExprKind::ClassLocal(name) if name.as_str()=="source")
    ));
    assert!(
        outer
            .iter()
            .any(|(_, expr)| matches!(expr.kind,ExprKind::Lambda(func) if func==id))
    );
    assert!(
        module
            .vars
            .iter()
            .all(|(_, var)| var.name.as_str() != "source")
    );
}

#[test]
fn class_generator_site_never_grants_other_comprehensions_or_scope() {
    for source in [
        "class C:\n    data=[x for x in (1,2)]\n",
        "class C:\n    data=tuple(x+y for x in (1,2) for y in (3,4))\n",
        "class C:\n    data=tuple((lambda: x) for x in (1,2))\n",
        "class C:\n    data=tuple(__class__ for x in (1,2))\n",
        "class C:\n    data=tuple(super for x in (1,2))\n",
        "class C:\n    if True:\n        data=tuple(x for x in (1,2))\n",
        "class C:\n    data: tuple=tuple(x for x in (1,2))\n",
        "class B: pass\nclass C(B):\n    data=tuple(x for x in (1,2))\n",
        "def keep(cls): return cls\n@keep\nclass C:\n    data=tuple(x for x in (1,2))\n",
        "def make():\n    class C:\n        data=tuple(x for x in (1,2))\n    return C\n",
        "try:\n    class C:\n        data=tuple(x for x in (1,2))\nexcept Exception: pass\n",
    ] {
        let (_, diagnostics) = lower(source);
        assert!(
            diagnostics.iter().any(|d| d.code == Some("E0100")),
            "{source}: {diagnostics:?}"
        );
    }
    let source = "class C:\n    data=tuple(x for x in (1,2))\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("guard_gen.py", source);
    let (parsed, _) = ryupy_syntax::parse(file, source);
    for info in [
        ModuleInfo {
            instance_globals: true,
            ..Default::default()
        },
        ModuleInfo {
            foreign_class_construction: true,
            ..Default::default()
        },
    ] {
        let (_, diagnostics) = lower_module(&parsed, &info, source);
        assert!(!diagnostics.is_empty(), "{info:?}");
    }
}

#[test]
fn control_class_publication_reads_real_prior_slot_and_keeps_internal_identity() {
    let (module, diagnostics) = lower(
        "Published=7\ndef observe():\n    return Published\ntry:\n    class Published:\n        before=observe()\n        def read(self, x=Published):\n            return x\nexcept ValueError:\n    pass\nresult=Published\n",
    );
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (id, class) = module
        .classes
        .iter()
        .find(|(_, class)| class.name.as_str() == "Published")
        .unwrap();
    assert!(class.ordinary_control_publication);
    assert!(class.base.is_none() && class.ordinary_mi_bases.is_none());
    assert!(!class.deferred_runtime_base && !class.materialize_instance_dictionary);
    let binding = class.decorated_binding.expect("必须是真实公开模块槽");
    assert!(module.vars[binding].is_global);
    assert_eq!(module.vars[binding].name.as_str(), "Published");
    let mut reads = 0;
    for (_, function) in module.functions.iter() {
        for (_, expr) in function.body.exprs.iter() {
            if matches!(expr.kind, ExprKind::ModuleVar(var) if var == binding) {
                reads += 1;
            }
            assert!(!matches!(expr.kind, ExprKind::Class(class) if class == id));
        }
    }
    assert!(reads >= 3);
}

#[test]
fn control_class_publication_preserves_old_static_and_opaque_domains() {
    for source in [
        "class Candidate:\n    value=7\n",
        "class Root:\n    pass\nclass Derived(Root):\n    pass\nif True:\n    class Candidate:\n        value=7\n",
        "if True:\n    class Candidate:\n        value=7\ndef typed(v: Candidate):\n    return v\n",
        "if True:\n    class Candidate:\n        pass\nitem=Candidate()\nprint(vars(item))\n",
        "if True:\n    class Candidate:\n        field=(1 for n in range(2))\n",
        "if True:\n    class Candidate:\n        def owner(self):\n            return __class__\n",
    ] {
        let (module, _) = lower(source);
        assert!(
            module
                .classes
                .iter()
                .all(|(_, class)| !class.ordinary_control_publication),
            "{source}"
        );
    }
    let (module, diagnostics) = lower(
        "if True:\n    class Candidate:\n        pass\nif False:\n    class Candidate:\n        pass\n",
    );
    assert!(
        diagnostics
            .iter()
            .any(|diagnostic| diagnostic.code == Some("E0102")),
        "{diagnostics:?}"
    );
    assert!(
        module
            .classes
            .iter()
            .all(|(_, class)| !class.ordinary_control_publication)
    );
}
