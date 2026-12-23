//! 旧模式普通直属类的窄生成器表达式站点。
//! 左most iterable属于类体；隐式生成器沿既有模块父作用域执行，绝不捕获类namespace。
use rustc_hash::FxHashSet;
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr};

use crate::comprehension_ast::Comprehension;

#[derive(Clone, Debug, Default)]
pub(crate) struct Plan {
    sites: FxHashSet<TextRange>,
    assignments: FxHashSet<TextRange>,
}
impl Plan {
    pub(crate) fn is_empty(&self) -> bool {
        self.sites.is_empty()
    }
    pub(crate) fn permits(&self, range: TextRange) -> bool {
        self.sites.contains(&range)
    }
    pub(crate) fn assignment(&self, range: TextRange) -> bool {
        self.assignments.contains(&range)
    }
}

// 一切需要新隐式class cell、名字改写、内层词法域或暂停语义的表达式先保留拒绝。
// 不改变旧普通函数中的推导式能力。
fn outside_slice(expr: &ast::Expr) -> bool {
    match expr {
        ast::Expr::Lambda(_)
        | ast::Expr::ListComp(_)
        | ast::Expr::DictComp(_)
        | ast::Expr::SetComp(_)
        | ast::Expr::Named(_)
        | ast::Expr::Await(_)
        | ast::Expr::Yield(_)
        | ast::Expr::YieldFrom(_) => true,
        ast::Expr::Name(name) => {
            let ident = name.id.as_str();
            matches!(ident, "__class__" | "super")
                || ident.starts_with("__") && !ident.ends_with("__")
        }
        _ => false,
    }
}

#[derive(Default)]
struct Interior {
    rejected: bool,
}
impl<'a> Visitor<'a> for Interior {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if outside_slice(expr) || matches!(expr, ast::Expr::Generator(_)) {
            self.rejected = true;
        } else if !self.rejected {
            walk_expr(self, expr);
        }
    }
}
fn eligible(comp: Comprehension<'_>) -> bool {
    let [generator] = comp.generators else {
        return false;
    };
    if generator.is_async || !matches!(generator.target, ast::Expr::Name(_)) {
        return false;
    }
    let mut interior = Interior::default();
    interior.visit_expr(&generator.target);
    interior.visit_expr(&generator.iter);
    interior.visit_expr(comp.elt);
    for filter in &generator.ifs {
        interior.visit_expr(filter);
    }
    !interior.rejected
}

#[derive(Default)]
struct RightHandSide {
    sites: Vec<TextRange>,
    rejected: bool,
}
impl<'a> Visitor<'a> for RightHandSide {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if self.rejected {
            return;
        }
        if let ast::Expr::Generator(_) = expr {
            if let Some(comp) = Comprehension::from_expr(expr)
                && eligible(comp)
            {
                self.sites.push(comp.range);
            } else {
                self.rejected = true;
            }
        } else if outside_slice(expr) {
            self.rejected = true;
        } else {
            walk_expr(self, expr);
        }
    }
}

/// 每个已认证直属类赋值RHS只接收一个同步单for生成器；外层普通表达式按原规则求值，
/// 包含call/元组星号等，但不穿越条件类体、其它推导式、lambda、方法或嵌套类。
pub(crate) fn plan(statements: &[ast::Stmt]) -> Plan {
    let mut result = Plan::default();
    for stmt in statements {
        let ast::Stmt::Assign(assign) = stmt else {
            continue;
        };
        if !matches!(assign.targets.as_slice(), [ast::Expr::Name(_)]) {
            continue;
        }
        let mut rhs = RightHandSide::default();
        rhs.visit_expr(&assign.value);
        if !rhs.rejected
            && let [range] = rhs.sites.as_slice()
        {
            result.sites.insert(*range);
            result.assignments.insert(assign.range());
        }
    }
    result
}
