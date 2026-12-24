//! 脚本身份不等于导入包：这里只识别可见的入口 __package__ 需求，不接入 globals。
use ryupy_syntax::{
    ParsedModule, ast,
    ast::visitor::{Visitor, walk_expr},
};

/// 当前 trace-generator 的初始化见证仍是独立合同，不在它的输入上换初值。
pub(crate) fn demanded(parsed: &ParsedModule) -> bool {
    #[derive(Default)]
    struct Scan {
        reads: bool,
        generator: bool,
    }
    impl<'a> Visitor<'a> for Scan {
        fn visit_expr(&mut self, expr: &'a ast::Expr) {
            match expr {
                ast::Expr::Name(n) if n.id.as_str() == "__package__" => self.reads = true,
                ast::Expr::Attribute(a) if a.attr.as_str() == "__package__" => self.reads = true,
                ast::Expr::Yield(_) | ast::Expr::YieldFrom(_) | ast::Expr::Generator(_) => {
                    self.generator = true
                }
                _ => {}
            }
            if !self.generator {
                walk_expr(self, expr);
            }
        }
    }
    let mut scan = Scan::default();
    for stmt in &parsed.module.body {
        scan.visit_stmt(stmt);
    }
    scan.reads && !scan.generator
}

#[cfg(test)]
mod tests {
    use crate::{AssignTarget, ExprKind, Literal, ModuleInfo, StmtKind};
    fn initial(source: &str, file_role: bool, name: &str) -> (bool, bool) {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("entry.py", source);
        let (parsed, errors) = ryupy_syntax::parse(file, source);
        assert!(errors.is_empty());
        let info = ModuleInfo {
            name: name.into(),
            file: "entry.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        };
        let (hir, errors) = crate::lower::lower_with_file_role(
            None,
            #[cfg(feature = "native-forward")]
            None,
            &parsed,
            &info,
            source,
            &[],
            &Default::default(),
            false,
            file_role,
            false,
            false,
        );
        assert!(errors.is_empty(), "{errors:?}");
        let body = &hir.functions[hir.main].body;
        for id in &body.root {
            if let StmtKind::Assign {
                target: AssignTarget::ModuleVar(slot),
                value,
            } = &body.stmts[*id].kind
                && hir.vars[*slot].name.as_str() == "__package__"
            {
                return (
                    matches!(body.exprs[*value].kind, ExprKind::Literal(Literal::None)),
                    matches!(hir.vars[*slot].annotation, Some(crate::TypeRef::Runtime)),
                );
            }
        }
        panic!("缺少模块包初值");
    }
    #[test]
    fn only_proven_file_entry_with_demand_changes_initial_package_not_trace_or_imports() {
        for (source, role, name, expected) in [
            (
                "def read():\n    return __package__\n",
                true,
                "__main__",
                true,
            ),
            (
                "def read():\n    return __package__\n",
                false,
                "__main__",
                false,
            ),
            (
                "def read():\n    return __package__\n",
                true,
                "ordinary",
                false,
            ),
            ("def read():\n    return 43\n", true, "__main__", false),
            (
                "def read():\n    yield __package__\n",
                true,
                "__main__",
                false,
            ),
        ] {
            assert_eq!(initial(source, role, name), (expected, expected));
        }
    }
}
