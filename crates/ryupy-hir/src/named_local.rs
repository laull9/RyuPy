//! PEP 572：候选范围限普通同步函数正文；不能跨越嵌套词法边界。
use crate::hir::Name;
use ryupy_base::TextRange;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};

pub(crate) fn candidates(body: &[ast::Stmt]) -> Vec<(Name, TextRange)> {
    #[derive(Default)]
    struct Scan(Vec<(Name, TextRange)>);
    impl<'a> Visitor<'a> for Scan {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            match stmt {
                ast::Stmt::ClassDef(_) | ast::Stmt::FunctionDef(_) => {}
                ast::Stmt::AnnAssign(ann) => {
                    if let Some(rhs) = &ann.value {
                        self.visit_expr(rhs);
                    }
                }
                _ => walk_stmt(self, stmt),
            }
        }
        fn visit_expr(&mut self, expr: &'a ast::Expr) {
            match expr {
                ast::Expr::Lambda(_)
                | ast::Expr::ListComp(_)
                | ast::Expr::SetComp(_)
                | ast::Expr::DictComp(_)
                | ast::Expr::Generator(_) => {}
                ast::Expr::Named(named) => {
                    if let ast::Expr::Name(name) = named.target.as_ref() {
                        self.0.push((Name::from(name.id.as_str()), named.range));
                    }
                    self.visit_expr(&named.value);
                }
                _ => walk_expr(self, expr),
            }
        }
    }
    let mut scan = Scan::default();
    for stmt in body {
        scan.visit_stmt(stmt);
    }
    scan.0
}

#[cfg(test)]
mod tests {
    fn refused(source: &str, info: &crate::ModuleInfo) {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("named.py", source);
        let (parsed, errors) = ryupy_syntax::parse(file, source);
        assert!(errors.is_empty(), "{errors:?}");
        let (_, errors) = crate::lower_module(&parsed, info, source);
        assert!(
            errors.iter().any(|d| d.code == Some("E0100")),
            "{source}: {errors:?}"
        );
    }
    #[test]
    fn no_other_owners_or_cells() {
        for source in [
            "(x := 1)\n",
            "class C:\n    y = (x := 1)\n",
            "def f():\n    global x\n    return (x := 2)\n",
            "def f():\n    x = 0\n    def g():\n        nonlocal x\n        return (x := 3)\n",
            "def f():\n    def g(): return x\n    return (x := 4)\n",
            "def f():\n    yield (x := 5)\n",
            "def f():\n    return lambda: (x := 6)\n",
            "def f():\n    return ((x := i) for i in range(3))\n",
            "def f():\n    return [(x := i) for i in range(3)]\n",
            "def f():\n    def g(x=(x := 7)): pass\n",
            "async def f():\n    return (x := 8)\n",
        ] {
            refused(source, &crate::ModuleInfo::default());
        }
    }

    #[test]
    fn default_backend_only() {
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
            refused("def f():\n    return (x := 1)\n", &info);
        }
    }
}
