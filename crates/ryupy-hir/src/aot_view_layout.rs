//! 默认 AOT 只选静态可核的普通视图布局；真实根、执行身份和槽仍由运行时核验。
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_syntax::ast;

pub fn candidates(body: &[ast::Stmt]) -> Vec<(String, usize, String)> {
    // 不含直接候选根的模块只扫顶层一次，不建立全模块名称/布局表。
    if !body.iter().any(|s| {
        matches!(s, ast::Stmt::ImportFrom(i)
        if i.level == 0 && i.module.as_ref().is_some_and(|m| m.as_str()=="collections.abc")
        && i.names.iter().any(|n|matches!(n.name.as_str(), "Mapping" | "Set")))
    }) || crate::linked_diamond::has_open_bindings(body)
    {
        return Vec::new();
    }
    let plans: FxHashMap<_, _> = crate::ordinary_mi::native_view_candidates(body)
        .into_iter()
        .map(|(name, n, key)| (name, (n, key)))
        .collect();
    let mut proved = FxHashMap::<String, FxHashSet<String>>::default();
    let mut result = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        let Some((n, key)) = plans.get(c.name.as_str()) else {
            continue;
        };
        let inherited = if let Some(parent) = key.strip_prefix("local:") {
            let Some(slots) = proved.get(parent) else {
                continue;
            };
            slots.clone()
        } else {
            FxHashSet::default()
        };
        if let Some(slots) = layout(c, inherited) {
            proved.insert(c.name.to_string(), slots);
            result.push((c.name.to_string(), *n, key.clone()));
        }
    }
    result
}

fn layout(c: &ast::StmtClassDef, mut slots: FxHashSet<String>) -> Option<FxHashSet<String>> {
    if c.type_params.is_some() {
        return None;
    }
    let mut explicit = false;
    let mut methods = FxHashSet::default();
    for stmt in &c.body {
        match stmt {
            ast::Stmt::Pass(_) => (),
            ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_)) => (),
            ast::Stmt::FunctionDef(f)
                if f.decorator_list.is_empty()
                    && !f.is_async
                    && f.type_params.is_none()
                    && !matches!(
                        f.name.as_str(),
                        "__new__"
                            | "__init_subclass__"
                            | "__class_getitem__"
                            | "__mro_entries__"
                            | "__prepare__"
                            | "__set_name__"
                            | "__classcell__"
                            | "__getattribute__"
                            | "__setattr__"
                            | "__delattr__"
                            | "__slots__"
                            | "__bases__"
                            | "__base__"
                            | "__mro__"
                            | "__class__"
                            | "__metaclass__"
                            | "__dict__"
                            | "__weakref__"
                    )
                    && methods.insert(f.name.as_str()) =>
            {
                ()
            }
            ast::Stmt::Assign(a)
                if !explicit
                    && matches!(a.targets.as_slice(),
                [ast::Expr::Name(n)] if n.id.as_str() == "__slots__") =>
            {
                explicit = true;
                let ast::Expr::Tuple(t) = &*a.value else {
                    return None;
                };
                for item in &t.elts {
                    let ast::Expr::StringLiteral(s) = item else {
                        return None;
                    };
                    let name = s.value.to_str();
                    let mut bytes = name.bytes();
                    if name.starts_with("__")
                        || !bytes
                            .next()
                            .is_some_and(|b| b == b'_' || b.is_ascii_alphabetic())
                        || !bytes.all(|b| b == b'_' || b.is_ascii_alphanumeric())
                        || !slots.insert(name.to_owned())
                    {
                        return None;
                    }
                }
            }
            _ => return None,
        }
    }
    (!methods.iter().any(|name| slots.contains(*name))).then_some(slots)
}
