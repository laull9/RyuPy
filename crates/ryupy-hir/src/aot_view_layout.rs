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
    let relative = relative_bindings(body);
    let mut proved = FxHashMap::<String, FxHashSet<String>>::default();
    let mut result = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        let Some((n, key)) = plans.get(c.name.as_str()) else {
            continue;
        };
        // 全局身份表没有 package 上下文，不能把相对导入写入当成不存在。
        if relative.contains(c.name.as_str())
            || c.arguments.as_ref().is_some_and(|a| {
                a.args.iter().any(
                    |base| matches!(base,ast::Expr::Name(n) if relative.contains(n.id.as_str())),
                )
            })
        {
            continue;
        }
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

// 只保守移除相对导入实际写过的命名，不关闭含无关相对依赖的模块。
fn relative_bindings(body: &[ast::Stmt]) -> FxHashSet<&str> {
    use ryupy_syntax::ast::visitor::{Visitor, walk_stmt};
    #[derive(Default)]
    struct Relative<'a>(FxHashSet<&'a str>);
    impl<'a> Visitor<'a> for Relative<'a> {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            match stmt {
                ast::Stmt::ImportFrom(i) if i.level != 0 => {
                    for alias in &i.names {
                        self.0
                            .insert(alias.asname.as_ref().unwrap_or(&alias.name).as_str());
                    }
                }
                ast::Stmt::FunctionDef(_) | ast::Stmt::ClassDef(_) => {}
                _ => walk_stmt(self, stmt),
            }
        }
    }
    let mut rel = Relative::default();
    for stmt in body {
        rel.visit_stmt(stmt);
    }
    rel.0
}

/// 跨源码普通菱形的默认域不支持固定槽或类体字段；仅共享方法声明的求值证明。
pub(crate) fn plain_dictionary_class(c: &ast::StmtClassDef) -> bool {
    c.body.iter().all(|s| !matches!(s, ast::Stmt::Assign(_)))
        && layout(c, FxHashSet::default()).is_some()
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
                    // 方法体延迟执行；默认值和注解却能在类体执行期间改变布局或基值。
                    && f.returns.is_none()
                    && f.parameters.iter().all(|arg|arg.annotation().is_none())
                    && f.parameters.iter_non_variadic_params().all(|arg|
                        arg.default.as_deref().is_none_or(|v|matches!(v,
                            ast::Expr::StringLiteral(_) | ast::Expr::NumberLiteral(_) |
                            ast::Expr::BooleanLiteral(_) | ast::Expr::NoneLiteral(_))))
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

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn aot_view_layout_method_definition_effects_and_nonabsolute_imports_stay_closed() {
        for (src, count) in [
            (
                "from collections.abc import Mapping as M\nfrom .peer import Decoy as M\nclass V(M): pass",
                0,
            ),
            (
                "from collections.abc import Mapping as M\nclass V(M): pass\nfrom .peer import Decoy as V\nclass W(V): pass",
                0,
            ),
            (
                "from collections.abc import Mapping as M\nif True:\n    from ..peer import Decoy as M\nclass V(M): pass",
                0,
            ),
            (
                "from collections.abc import Mapping as M\nfrom .peer import Other\nclass V(M): pass",
                1,
            ),
            (
                "from collections.abc import Mapping as M\nclass V(M):\n    def f(self,x=1,*,y=None): pass\nclass W(V): pass",
                2,
            ),
            (
                "from collections.abc import Mapping as M\ndef effect(): return 1\nclass V(M):\n    def f(self,x=effect()): pass\nclass W(V): pass",
                0,
            ),
            (
                "from collections.abc import Mapping as M\nclass V(M):\n    def f(self,x: effect()): pass",
                0,
            ),
            (
                "from collections.abc import Mapping as M\nclass V(M):\n    def f(self)->effect(): pass",
                0,
            ),
            (
                "from .collections.abc import Mapping as M\nclass V(M): pass",
                0,
            ),
            (
                "from collections.abc import Mapping as M\nfrom anywhere import *\nclass V(M): pass",
                0,
            ),
        ] {
            let mut db = ryupy_base::SourceDb::default();
            let f = db.add("views.py", src);
            let (parsed, ds) = ryupy_syntax::parse(f, src);
            assert!(ds.is_empty(), "{ds:?}");
            assert_eq!(candidates(&parsed.module.body).len(), count, "{src}");
        }
    }
}
