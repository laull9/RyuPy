//! 模块函数名碰撞的公开槽：登记早于函数体，定义位置发布，局部/类原边界不变。
use crate::*;

fn lower_result(source: &str) -> (Module, Vec<ryupy_base::Diagnostic>) {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("module_bindings.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    lower_module(&parsed, &ModuleInfo::default(), source)
}

fn lower(source: &str) -> Module {
    let (module, diagnostics) = lower_result(source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    module
}

fn public_definitions(module: &Module, name: &str) -> (ModuleVarId, Vec<FuncId>) {
    let slots: Vec<_> = module
        .vars
        .iter()
        .filter(|(_, var)| var.name.as_str() == name)
        .collect();
    assert_eq!(slots.len(), 1, "同名必须只有一个公开槽");
    let (slot, var) = slots[0];
    assert!(var.is_global, "函数对象槽不能被第一次整数赋值静态化");
    let definitions: Vec<_> = module.functions[module.main]
        .body
        .stmts
        .iter()
        .filter_map(|(_, stmt)| match &stmt.kind {
            StmtKind::DecoratedDef {
                func,
                target: AssignTarget::ModuleVar(id),
                ..
            } if *id == slot => Some(*func),
            _ => None,
        })
        .collect();
    assert!(!definitions.is_empty());
    let mut reads = 0;
    for (_, function) in module.functions.iter() {
        for (_, expr) in function.body.exprs.iter() {
            if matches!(expr.kind, ExprKind::ModuleVar(id) if id == slot) {
                reads += 1;
            }
            assert!(
                !matches!(expr.kind, ExprKind::Func(id) if definitions.contains(&id)),
                "源码不能从公开绑定绕回任一私有FuncId"
            );
        }
    }
    assert!(reads > 0);
    (slot, definitions)
}

#[test]
fn module_function_binding_collects_existing_binding_forms_before_all_bodies() {
    // 全部用同一公共名字，但每个独立模块只覆盖一种既有收集器入口。
    for binding in [
        "f = 3\n",
        "f: int\n",
        "f = 1\nf += 2\n",
        "f = other = 1\n",
        "f, other = (1, 2)\n",
        "for f in [1, 2]:\n    pass\n",
        "with manager as f:\n    pass\n",
        "try:\n    pass\nexcept ValueError as f:\n    pass\n",
        "from math import sqrt as f\n",
        "import math as f\n",
        "def change():\n    global f\n    f = 9\n",
        "def outer():\n    def inner():\n        global f\n    return inner\n",
        "if False:\n    def f():\n        return 0\n",
    ] {
        let source =
            format!("def observe():\n    return f\n{binding}def f():\n    return f\nprint(f)\n");
        let module = lower(&source);
        let (slot, definitions) = public_definitions(&module, "f");
        assert_eq!(definitions.len(), 1, "只有直接顶层def走此发布节点");
        let observe = module
            .functions
            .iter()
            .find(|(_, f)| f.name.as_str() == "observe")
            .unwrap()
            .1;
        assert!(
            observe
                .body
                .exprs
                .iter()
                .any(|(_, expr)| matches!(expr.kind, ExprKind::ModuleVar(id) if id == slot)),
            "在碰撞/定义之前降级的函数体也必须late读公开槽"
        );
    }
}

#[test]
fn module_function_binding_repeated_def_has_distinct_ids_and_shared_public_slot() {
    let module = lower(
        "def f(value=[]):\n    return value\nsaved = f\ndef f(value=[]):\n    return f\nprint(saved, f)\n",
    );
    let (_, definitions) = public_definitions(&module, "f");
    assert_eq!(definitions.len(), 2);
    assert_ne!(definitions[0], definitions[1]);
    assert!(
        definitions
            .iter()
            .all(|id| module.top_functions.contains(id))
    );
    assert!(!module.functions[module.main].body.stmts.iter().any(|(_, stmt)|
        matches!(stmt.kind, StmtKind::FunctionDefaults(func) if definitions.contains(&func))));
}

#[test]
fn module_function_binding_defaults_read_old_public_value_and_locals_keep_priority() {
    let module = lower(
        "f = 1\ndef f(value=f):\n    return f\ndef local(f):\n    return f\ndef outer(f):\n    def inner():\n        return f\n    return inner\nprint(f)\n",
    );
    let (slot, definitions) = public_definitions(&module, "f");
    let default = module.functions[definitions[0]].params[0].default.unwrap();
    assert!(
        matches!(module.functions[module.main].body.exprs[default].kind, ExprKind::ModuleVar(id) if id == slot)
    );
    let local = module
        .functions
        .iter()
        .find(|(_, f)| f.name.as_str() == "local")
        .unwrap()
        .1;
    assert!(
        local
            .body
            .exprs
            .iter()
            .any(|(_, expr)| matches!(expr.kind, ExprKind::Local(_)))
    );
    assert!(
        !local
            .body
            .exprs
            .iter()
            .any(|(_, expr)| matches!(expr.kind, ExprKind::ModuleVar(id) if id == slot))
    );
    let inner = module
        .functions
        .iter()
        .find(|(_, f)| f.name.as_str() == "inner")
        .unwrap()
        .1;
    assert!(
        inner
            .body
            .exprs
            .iter()
            .any(|(_, expr)| matches!(expr.kind, ExprKind::Free(_)))
    );
}

#[test]
fn module_function_binding_preserves_clean_helpers_and_class_admission() {
    let module = lower(
        "def f(value: int) -> int:\n    return value\ndef local():\n    f = 1\n    return f\nprint(f(3))\n",
    );
    assert!(!module.vars.iter().any(|(_, var)| var.name.as_str() == "f"));
    assert!(
        module.functions[module.main]
            .body
            .exprs
            .iter()
            .any(|(_, expr)| matches!(expr.kind, ExprKind::Func(_)))
    );
    for source in [
        "class f:\n    pass\ndef f():\n    pass\nf = 1\n",
        "def f():\n    pass\nclass f:\n    pass\nf = 1\n",
        "class f:\n    pass\nclass f:\n    pass\n",
    ] {
        let (_, diagnostics) = lower_result(source);
        assert!(
            diagnostics.iter().any(|d| d.code == Some("E0102")),
            "{diagnostics:?}"
        );
    }
    // 原dynamic_names允许的重复装饰类不能被新增集合选择器收紧。
    let module = lower(
        "def keep(value):\n    return value\n@keep\nclass Ordered:\n    pass\ntry:\n    @keep\n    class Ordered:\n        pass\nexcept ValueError:\n    pass\n",
    );
    assert_eq!(module.classes.len(), 2);
    assert!(
        module
            .classes
            .iter()
            .all(|(_, class)| class.decorated_binding.is_some())
    );
}

#[test]
fn ordinary_class_assignment_uses_one_public_slot_without_erasing_the_internal_class() {
    let module = lower(
        "class Root:\n    pass\nclass Fresh:\n    pass\ndef read(): return Root\nold = Root\nRoot = Fresh\nprint(Root, Fresh)\n",
    );
    let (root, cls) = module
        .classes
        .iter()
        .find(|(_, c)| c.name.as_str() == "Root")
        .unwrap();
    let slot = cls.decorated_binding.unwrap();
    assert!(module.vars[slot].is_global);
    assert_eq!(module.vars[slot].name.as_str(), "Root");
    assert_eq!(
        module
            .vars
            .iter()
            .filter(|(_, v)| v.name.as_str() == "Root")
            .count(),
        1
    );
    let mut reads = 0;
    for (_, f) in module.functions.iter() {
        for (_, expr) in f.body.exprs.iter() {
            assert!(!matches!(expr.kind,ExprKind::Class(id) if id==root));
            reads += usize::from(matches!(expr.kind,ExprKind::ModuleVar(id) if id==slot));
        }
    }
    assert_eq!(reads, 3);
    let (fresh, cls) = module
        .classes
        .iter()
        .find(|(_, c)| c.name.as_str() == "Fresh")
        .unwrap();
    assert!(cls.decorated_binding.is_none());
    assert!(
        module.functions[module.main]
            .body
            .exprs
            .iter()
            .any(|(_, e)| matches!(e.kind,ExprKind::Class(id) if id==fresh))
    );
    let local = lower("class C:\n    pass\ndef f():\n    C = 2\n    return C\n");
    assert!(
        local
            .classes
            .iter()
            .all(|(_, c)| c.decorated_binding.is_none())
    );
    for source in [
        "class C: pass\nclass C: pass\nC=2\n",
        "class C: pass\nC=1\ndef C(): pass\n",
    ] {
        assert!(
            lower_result(source)
                .1
                .iter()
                .any(|d| d.code == Some("E0102"))
        );
    }
}

#[test]
fn global_root_write_uses_existing_slot_only_for_same_scope_assignment() {
    let module = lower(
        "class C: pass\ndef swap(f):\n    global C\n    C = f(C)\ndef read(): return C\nprint(C)\n",
    );
    let (root, class) = module.classes.iter().next().unwrap();
    let slot = class.decorated_binding.unwrap();
    assert!(module.vars[slot].is_global);
    assert_eq!(
        module
            .vars
            .iter()
            .filter(|(_, v)| v.name.as_str() == "C")
            .count(),
        1
    );
    for (_, function) in module.functions.iter() {
        assert!(
            !function
                .body
                .exprs
                .iter()
                .any(|(_, e)| matches!(e.kind, ExprKind::Class(id) if id == root))
        );
    }
    // 不把全模块 global 声明表与其它作用域的普通同名绑定做笛卡尔积。
    for body in [
        "def declare():\n    global C\n    pass\ndef other():\n    C = 42\n",
        "def declare():\n    global C\n    def local():\n        C = 42\n",
        "def declare():\n    global C\n    class Local:\n        C = 42\n",
        "def declare(C=C):\n    C = 42\n",
        "def declare():\n    global C\n    C.x = 42\n",
    ] {
        let module = lower(&format!("class C: pass\n{body}"));
        let (_, class) = module
            .classes
            .iter()
            .find(|(_, c)| c.name.as_str() == "C")
            .unwrap();
        assert!(class.decorated_binding.is_none(), "{body}");
    }
    for source in [
        "class C: pass\nclass C: pass\ndef set_c():\n    global C\n    C = 42\n",
        "class C: pass\ndef C(): pass\ndef set_c():\n    global C\n    C = 42\n",
    ] {
        assert!(
            lower_result(source)
                .1
                .iter()
                .any(|d| d.code == Some("E0102")),
            "{source}"
        );
    }
}

#[test]
fn direct_import_and_later_root_class_share_the_public_binding() {
    for source in [
        "from origin import make as Factory\nfirst = Factory()\nclass Factory: pass\nsecond = Factory()\n",
        "import origin as Factory\nfirst = Factory\nclass Factory: pass\nsecond = Factory()\n",
    ] {
        let module = lower(source);
        let (class_id, cls) = module.classes.iter().next().unwrap();
        let slot = cls
            .decorated_binding
            .expect("import and class share a module slot");
        assert!(module.vars[slot].is_global);
        assert_eq!(module.vars[slot].name.as_str(), "Factory");
        let body = &module.functions[module.main].body;
        assert!(
            body.stmts
                .iter()
                .any(|(_, stmt)| matches!(stmt.kind, StmtKind::ClassDef(id) if id == class_id))
        );
        assert_eq!(
            body.exprs
                .iter()
                .filter(|(_, e)| matches!(e.kind, ExprKind::ModuleVar(id) if id == slot))
                .count(),
            2,
        );
        assert!(
            !body
                .exprs
                .iter()
                .any(|(_, e)| matches!(e.kind, ExprKind::Class(id) if id == class_id))
        );
    }
    let stable = lower(
        "class Factory: pass\ndef helper():\n    from origin import make as Factory\n    return Factory\n",
    );
    assert!(
        stable
            .classes
            .iter()
            .all(|(_, cls)| cls.decorated_binding.is_none())
    );
}

#[test]
fn conditional_import_rebinds_at_execution_not_at_declaration() {
    let module = lower(
        "def choose(): return True\nclass Factory: pass\nif choose():\n    from origin import make as Factory\nelse:\n    from origin import other as Factory\nprint(Factory, Factory())\n",
    );
    let (class_id, class) = module.classes.iter().next().unwrap();
    let slot = class
        .decorated_binding
        .expect("conditional import shares class slot");
    assert!(module.vars[slot].is_global);
    let body = &module.functions[module.main].body;
    let class_stmt = body
        .root
        .iter()
        .position(|id| matches!(body.stmts[*id].kind, StmtKind::ClassDef(id) if id == class_id))
        .unwrap();
    let if_stmt = body
        .root
        .iter()
        .position(|id| matches!(body.stmts[*id].kind, StmtKind::If { .. }))
        .unwrap();
    assert!(class_stmt < if_stmt);
    assert!(
        !body
            .root
            .iter()
            .any(|id| matches!(body.stmts[*id].kind, StmtKind::ImportFrom { .. }))
    );
    let StmtKind::If { then_, else_, .. } = &body.stmts[body.root[if_stmt]].kind else {
        unreachable!();
    };
    for arm in [then_, else_] {
        let [stmt] = arm.as_slice() else {
            panic!("expected one import per arm")
        };
        let StmtKind::ImportFrom { names, .. } = &body.stmts[*stmt].kind else {
            panic!("import must stay in the conditional arm");
        };
        assert_eq!(names[0].1, Binding::ModuleVar(slot));
    }
    assert_eq!(
        body.exprs
            .iter()
            .filter(|(_, e)| matches!(e.kind, ExprKind::ModuleVar(id) if id == slot))
            .count(),
        2
    );
    assert!(
        !body
            .exprs
            .iter()
            .any(|(_, e)| matches!(e.kind, ExprKind::Class(id) if id == class_id))
    );
}

#[test]
fn import_binding_discovery_does_not_enter_nested_function_scope() {
    let module = lower(
        "class Factory: pass\ndef helper():\n    if True:\n        from origin import make as Factory\n    return Factory\nprint(Factory())\n",
    );
    let (_, class) = module.classes.iter().next().unwrap();
    assert!(class.decorated_binding.is_none());
}
