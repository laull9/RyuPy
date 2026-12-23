//! 只证明初始化时实际求值的构造；普通函数/方法内部交给同一原生编译器，不用其返回表达式猜效果。
use super::*;
use ast::visitor::{Visitor, walk_expr, walk_stmt};
#[derive(Default)]
struct Effects {
    imports: usize,
    unknown: bool,
}
impl<'a> Visitor<'a> for Effects {
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        if matches!(s, ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_)) {
            self.imports += 1;
        }
        walk_stmt(self, s);
    }
    fn visit_expr(&mut self, e: &'a ast::Expr) {
        if matches!(e,ast::Expr::Name(n) if matches!(n.id.as_str(),"eval"|"exec"|"__import__")) {
            self.unknown = true;
        }
        walk_expr(self, e);
    }
}
fn literal(e: &ast::Expr) -> bool {
    match e {
        ast::Expr::NoneLiteral(_)
        | ast::Expr::NumberLiteral(_)
        | ast::Expr::StringLiteral(_)
        | ast::Expr::BooleanLiteral(_) => true,
        ast::Expr::List(l) => l.elts.iter().all(literal),
        ast::Expr::Tuple(t) => t.elts.iter().all(literal),
        _ => false,
    }
}
fn header(f: &ast::StmtFunctionDef) -> bool {
    !f.is_async
        && f.decorator_list.is_empty()
        && f.type_params.is_none()
        && f.returns.is_none()
        && f.parameters.vararg.is_none()
        && f.parameters.kwarg.is_none()
        && f.parameters
            .iter()
            .all(|p| p.annotation().is_none() && p.default().is_none())
}
/// 首个闭域不把可调用模块正文、装饰器或自定义 __all__ 序列视为已证明的执行效果。
pub fn qualified_initializer(p: &ParsedModule, package: bool) -> Result<bool, Option<TextRange>> {
    let mut all = Effects::default();
    all.visit_body(&p.module.body);
    let mut count = 0;
    let mut class = false;
    let mut list = false;
    for s in &p.module.body {
        match s {
            ast::Stmt::ImportFrom(_) => {
                count += 1;
                list = false;
            }
            ast::Stmt::FunctionDef(f) if header(f) => {
                if f.name.as_str() == "__all__" {
                    list = false;
                }
            }
            ast::Stmt::ClassDef(c)
                if !package
                    && c.decorator_list.is_empty()
                    && c.type_params.is_none()
                    && c.arguments.is_none()
                    && c.body.iter().all(|s| {
                        matches!(s, ast::Stmt::Pass(_))
                            || matches!(s,ast::Stmt::FunctionDef(f) if header(f))
                    }) =>
            {
                class = true;
                if c.name.as_str() == "__all__" {
                    list = false;
                }
            }
            ast::Stmt::Assign(a)
                if matches!(a.targets.as_slice(), [ast::Expr::Name(_)]) && literal(&a.value) =>
            {
                if matches!(&a.targets[0],ast::Expr::Name(n) if n.id.as_str()=="__all__") {
                    list = matches!(*a.value, ast::Expr::List(_));
                }
            }
            ast::Stmt::AugAssign(a)
                if list
                    && a.op == ast::Operator::Add
                    && matches!(&*a.target,ast::Expr::Name(n) if n.id.as_str()=="__all__")
                    && matches!(&*a.value,ast::Expr::List(l) if l.elts.iter().all(literal)) => {}
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(*e.value, ast::Expr::StringLiteral(_)) => {}
            _ => return Err(Some(ryupy_base::Ranged::range(s))),
        }
    }
    (!all.unknown && all.imports == count)
        .then_some(class)
        .ok_or(None)
}
pub fn qualified_sites(
    owner: &str,
    total: u32,
    sites: Vec<(TextRange, u32)>,
) -> Option<StarExports> {
    let range = sites.first()?.0;
    Some(StarExports {
        graph_sites: Some(std::sync::Arc::new(sites.into_iter().collect())),
        instance: Some((
            owner.into(),
            range,
            ryupy_base::StableStarRole::QualifiedOrigin(total),
        )),
        direct: Default::default(),
        facade: false,
        explicit: false,
        names: vec![],
    })
}
