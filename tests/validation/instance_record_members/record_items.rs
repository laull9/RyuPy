//! 先完成所有纯字段，再允许单接收者同步方法；类词法授权不转授嵌套作用域。
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};

#[derive(Default)]
struct Nested(bool);
impl<'a> Visitor<'a> for Nested {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        self.0 |= matches!(stmt, ast::Stmt::ClassDef(_) | ast::Stmt::FunctionDef(_)
            | ast::Stmt::AnnAssign(_) | ast::Stmt::Nonlocal(_));
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        self.0 |= matches!(expr, ast::Expr::Lambda(_) | ast::Expr::Generator(_))
            || matches!(expr, ast::Expr::Name(n) if matches!(n.id.as_str(), "super" | "__class__"));
        walk_expr(self, expr);
    }
}
pub(super) fn record_items(items: &[ast::Stmt]) -> bool {
    let mut names = std::collections::BTreeSet::new();
    let mut methods = false;
    for item in items {
        match item {
            ast::Stmt::AnnAssign(field) if !methods && field.simple && field.value.is_none()
                && matches!(field.annotation.as_ref(), ast::Expr::Name(n) if !n.id.as_str().starts_with("__")) => {
                let ast::Expr::Name(n) = field.target.as_ref() else {return false};
                if n.id.as_str().starts_with('_') || !names.insert(n.id.as_str()) {return false;}
            }
            ast::Stmt::FunctionDef(f) if !names.is_empty() => {
                methods = true;
                let key = f.name.as_str();
                let getter = match f.decorator_list.as_slice() {
                    [] => false,
                    [d] if matches!(&d.expression, ast::Expr::Name(n) if n.id.as_str()=="property") => true,
                    _ => return false,
                };
                let p = &f.parameters;
                let mut nested = Nested::default();
                nested.visit_body(&f.body);
                if matches!(f.body.first(), Some(ast::Stmt::Expr(stmt)) if matches!(&*stmt.value, ast::Expr::StringLiteral(_)))
                    || nested.0 || f.is_async || f.type_params.is_some() || f.returns.is_some()
                    || p.args.len()!=1 || p.args[0].default.is_some() || p.iter().any(|a| a.annotation().is_some())
                    || !p.posonlyargs.is_empty() || !p.kwonlyargs.is_empty() || p.kwarg.is_some() || p.vararg.is_some()
                    || crate::generator_scan::contains_yield(&f.body)
                    || (key.starts_with('_') && !(getter && matches!(key, "__version__" | "__author__")
                        || !getter && key == "__str__"))
                    || key == "property" || !names.insert(key) { return false; }
            }
            _ => return false,
        }
    }
    !names.is_empty()
}
