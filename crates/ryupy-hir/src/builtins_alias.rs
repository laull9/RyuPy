//! 导入形状只标注候选作用域；实际 LEGB 槽/属性读取和 callable 身份才决定执行，绝不按模块名直达。
use crate::expr::ExprLowerCtx;
use crate::{Builtin, CallArg, Expr, ExprId, ExprKind, Name};
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::Ranged;
use ryupy_syntax::ast;

#[derive(Debug, Default)]
pub(crate) struct Aliases {
    modules: FxHashSet<Name>,
    functions: FxHashMap<Name, &'static str>,
}
fn builtin(name: &str) -> Option<&'static str> {
    match name {
        "exec" => Some("exec"),
        "compile" => Some("compile"),
        "eval" => Some("eval"),
        _ => None,
    }
}
impl Aliases {
    pub(crate) fn collect(body: &[ast::Stmt]) -> Self {
        let mut out = Self::default();
        for stmt in body {
            match stmt {
                ast::Stmt::Import(i) => {
                    for a in &i.names {
                        if a.name.as_str() == "builtins" {
                            out.modules
                                .insert(Name::from(a.asname.as_ref().unwrap_or(&a.name).as_str()));
                        }
                    }
                }
                ast::Stmt::ImportFrom(i)
                    if i.level == 0
                        && i.module.as_ref().is_some_and(|n| n.as_str() == "builtins") =>
                {
                    for a in &i.names {
                        if let Some(f) = builtin(a.name.as_str()) {
                            out.functions.insert(
                                Name::from(a.asname.as_ref().unwrap_or(&a.name).as_str()),
                                f,
                            );
                        }
                    }
                }
                _ => {}
            }
        }
        out
    }
}
impl ExprLowerCtx<'_> {
    fn unshadowed_import(&self, n: &ast::ExprName) -> Option<Name> {
        let k = Name::from(n.id.as_str());
        (n.ctx == ast::ExprContext::Load
            && !self.func_scope.locals.contains_key(&k)
            && !self.func_scope.free.contains_key(&k)
            && !self.global_scope.names.contains_key(&k)
            && self.module_vars.contains_key(&k))
        .then_some(k)
    }
    pub(crate) fn imported_builtin_kind(&self, e: &ast::Expr) -> Option<&'static str> {
        if !self.global_scope.exec_values_enabled || self.class_names.is_some() {
            return None;
        }
        #[cfg(feature = "native-forward")]
        if self.global_scope.forward_sites.is_some() {
            return None;
        }
        match e {
            ast::Expr::Name(n) => self
                .global_scope
                .builtin_aliases
                .functions
                .get(&self.unshadowed_import(n)?)
                .copied(),
            ast::Expr::Attribute(a) if a.ctx == ast::ExprContext::Load => {
                let ast::Expr::Name(n) = &*a.value else {
                    return None;
                };
                self.global_scope
                    .builtin_aliases
                    .modules
                    .contains(&self.unshadowed_import(n)?)
                    .then(|| builtin(a.attr.as_str()))
                    .flatten()
            }
            _ => None,
        }
    }
    pub(crate) fn imported_builtin_value(&mut self, e: &ast::Expr) -> Option<ExprId> {
        let op = match self.imported_builtin_kind(e)? {
            "exec" => "@imported-exec-value",
            "compile" => "@imported-compile-value",
            "eval" => "@imported-eval-value",
            _ => return None,
        };
        let range = e.range();
        // 普通模块槽仍读取 live 绑定；属性仍执行实际对象协议。这里不构造 builtin 单例。
        let kind = match e {
            ast::Expr::Name(n) => {
                ExprKind::ModuleVar(*self.module_vars.get(&Name::from(n.id.as_str()))?)
            }
            ast::Expr::Attribute(a) => {
                let ast::Expr::Name(n) = &*a.value else {
                    return None;
                };
                let base = self.body.exprs.alloc(Expr {
                    kind: ExprKind::ModuleVar(*self.module_vars.get(&Name::from(n.id.as_str()))?),
                    range: n.range(),
                });
                ExprKind::Attribute {
                    base,
                    name: Name::from(a.attr.as_str()),
                }
            }
            _ => return None,
        };
        let value = self.body.exprs.alloc(Expr { kind, range });
        let callee = self.body.exprs.alloc(Expr {
            kind: ExprKind::Builtin(Builtin::Dynamic(op)),
            range,
        });
        Some(self.body.exprs.alloc(Expr {
            kind: ExprKind::Call {
                callee,
                args: vec![CallArg::Positional(value)],
            },
            range,
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_direct_absolute_import_declarations_offer_candidates() {
        let mut db = ryupy_base::SourceDb::default();
        let text = "import builtins as real\nfrom builtins import exec as publish, compile as freeze\nfrom .builtins import exec as relative\nif True:\n    from builtins import eval as conditional\ndef f():\n    import builtins as local\n";
        let file = db.add("test.py", text);
        let (p, e) = ryupy_syntax::parse(file, text);
        assert!(e.is_empty());
        let a = Aliases::collect(&p.module.body);
        assert!(a.modules.contains(&Name::from("real")));
        assert_eq!(a.modules.len(), 1);
        assert_eq!(a.functions.get(&Name::from("publish")), Some(&"exec"));
        assert_eq!(a.functions.get(&Name::from("freeze")), Some(&"compile"));
        assert_eq!(a.functions.len(), 2);
    }
}
