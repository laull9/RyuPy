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
    let ClassItemKind::StoreObjectAttr { target, ref name, value } = cls.body[2].kind else {
        panic!("文档复制必须保留在方法定义之后");
    };
    assert_eq!(name.as_str(), "__doc__");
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
fn object_store_is_ordered_and_does_not_bind_a_class_member() {
    let source = "class Box: pass\nclass Owner:\n    box = Box()\n    box.item = Box()\n";
    let (module, errors) = lower(source);
    assert!(errors.is_empty(), "{errors:?}");
    let owner = module.classes.iter().find(|(_, c)| c.name.as_str() == "Owner").unwrap().1;
    assert!(owner.decorated_binding.is_some());
    let ClassItemKind::StoreObjectAttr { target, ref name, .. } = owner.body[1].kind else {
        panic!("expected an object store");
    };
    assert_eq!(name.as_str(), "item");
    let exprs = &module.functions[module.main].body.exprs;
    assert!(matches!(&exprs[target].kind, ExprKind::ClassLocal(n) if n.as_str() == "box"));
}

#[test]
fn reject_implicit_receivers_and_mangling_in_object_stores() {
    for source in [
        "class C:\n    if True:\n        b=2\n    b.x=1\n",
        "b=2\nclass C:\n    b.x=1\n",
        "class C:\n    b=2\n    b.__x=1\n",
        "class C:\n    b=2\n    b().x=1\n",
        "class C:\n    b=2\n    b.x=b.y=1\n",
        "from dataclasses import dataclass\n@dataclass\nclass C:\n    b=2\n    b.x=1\n",
    ] {
        let (_, errors) = lower(source);
        assert!(!errors.is_empty(), "{source}");
    }
}

#[test]
fn class_dict_comp_separates_outer_iterator_and_inner_scope() {
    let source = "scale=7\nclass Table:\n    scale=10\n    items=[1,2]\n    table: int = {v: scale for v in items}\n";
    let (module, errors) = lower(source);
    assert!(errors.is_empty(), "{errors:?}");
    let cls = module.classes.iter().next().unwrap().1;
    assert!(cls.decorated_binding.is_some());
    assert!(matches!(cls.body[2].kind, ClassItemKind::Attr { ref name, .. } if name.as_str() == "table"));
    assert!(matches!(cls.body[3].kind, ClassItemKind::Annotation { .. }));
    let exprs = &module.functions[module.main].body.exprs;
    assert!(exprs.iter().any(|(_, e)| matches!(&e.kind, ExprKind::ClassLocal(n) if n.as_str() == "items")));
    assert!(!exprs.iter().any(|(_, e)| matches!(&e.kind, ExprKind::ClassLocal(n) if n.as_str() == "scale")));
}

#[test]
fn class_dict_comp_does_not_open_other_lexical_boundaries() {
    for source in [
        "class T:\n    x={i:locals() for i in [1]}\n",
        "class T:\n    x={i:__class__ for i in [1]}\n",
        "class T:\n    x={i:j for i in [1] for j in [2]}\n",
        "class T:\n    x=[i for i in [1]]\n",
        "class T:\n    x=({i:i for i in [1]},)\n",
        "class T:\n    def f(self,x={i:i for i in [1]}): pass\n",
    ] {
        let (_, errors) = lower(source);
        assert!(errors.iter().any(|e| e.message.contains("推导式暂不支持出现在此位置")), "{source}: {errors:?}");
    }
}

#[test]
fn module_control_flow_registers_class_dict_bodies_once() {
    let source = "try:\n    class T:\n        if True:\n            a: int = {x:x for x in [1]}\n        b={y:y for y in [2]}\nexcept ValueError:\n    pass\n";
    let (module, errors) = lower(source);
    assert!(errors.is_empty(), "{errors:?}");
    let count = module.functions.iter().filter(|(_, f)| f.name.as_str() == "<dictcomp>").count();
    assert_eq!(count, 2);
}
