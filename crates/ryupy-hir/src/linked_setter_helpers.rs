//! 普通 setter helper 的前序定义与精确零参构造位置；只描述静态来源，不发布类或基类权限。
use crate::hir::Name;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;
use std::collections::BTreeMap;

#[derive(Debug, Clone)]
pub struct LinkedSetterSite {
    pub helper: String,
    pub helper_range: TextRange,
    pub class: String,
    pub class_range: TextRange,
    pub target: String,
    pub store: TextRange,
}

impl LinkedSetterSite {
    pub fn token(&self) -> String {
        format!(
            "{}:{}",
            self.helper_range.start().to_usize(),
            self.helper_range.end().to_usize()
        )
    }
}

fn helper_shape(c: &ast::StmtClassDef) -> bool {
    if c.name.as_str().starts_with("__")
        || !c.decorator_list.is_empty()
        || c.type_params.is_some()
        || c.arguments
            .as_ref()
            .is_some_and(|a| !a.args.is_empty() || !a.keywords.is_empty())
    {
        return false;
    }
    let mut setter = false;
    for stmt in &c.body {
        match stmt {
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(e.value.as_ref(), ast::Expr::StringLiteral(_)) => {}
            ast::Stmt::FunctionDef(f)
                if f.name.as_str() == "__set__"
                    && !setter
                    && f.decorator_list.is_empty()
                    && !f.is_async
                    && f.type_params.is_none()
                    && f.returns.is_none()
                    && f.parameters.vararg.is_none()
                    && f.parameters.kwarg.is_none()
                    && f.parameters.kwonlyargs.is_empty()
                    && f.parameters.posonlyargs.len() + f.parameters.args.len() == 3
                    && f.parameters.iter().all(|p| p.annotation().is_none())
                    && f.parameters
                        .iter_non_variadic_params()
                        .all(|p| p.default.is_none()) =>
            {
                setter = true;
                // 定义期只允许普通函数；不为生成器或隐式类单元申请 helper。
                use ryupy_syntax::ast::visitor::{Visitor, walk_expr};
                struct Unsafe(bool);
                impl<'a> Visitor<'a> for Unsafe {
                    fn visit_expr(&mut self, expr: &'a ast::Expr) {
                        self.0 |= matches!(expr, ast::Expr::Yield(_) | ast::Expr::YieldFrom(_))
                            || matches!(expr, ast::Expr::Name(n) if matches!(n.id.as_str(),"__class__" | "super"));
                        walk_expr(self, expr);
                    }
                }
                let mut check = Unsafe(false);
                check.visit_body(&f.body);
                if check.0 {
                    return false;
                }
            }
            _ => return false,
        }
    }
    setter
}

pub(super) fn helpers(
    body: &[ast::Stmt],
    excluded: &FxHashSet<Name>,
) -> FxHashMap<String, TextRange> {
    body.iter()
        .filter_map(|stmt| {
            let ast::Stmt::ClassDef(c) = stmt else {
                return None;
            };
            (!excluded.contains(&Name::from(c.name.as_str())) && helper_shape(c))
                .then_some((c.name.to_string(), c.range()))
        })
        .collect()
}

// 在完整实际已选类图中重取一次精确的构造语句/定义区间；driver再校验对应 HIR/MIR。
pub fn linked_setter_sites(
    package: &str,
    body: &[ast::Stmt],
    family: &BTreeMap<String, String>,
) -> Vec<LinkedSetterSite> {
    let helpers = helpers(body, &super::unstable_bindings(package, body));
    let mut result = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        if !family
            .get(c.name.as_str())
            .is_some_and(|p| p.starts_with("@linked:@live:"))
        {
            continue;
        }
        for item in &c.body {
            let ast::Stmt::Assign(a) = item else {
                continue;
            };
            let [ast::Expr::Name(target)] = a.targets.as_slice() else {
                continue;
            };
            let ast::Expr::Call(call) = a.value.as_ref() else {
                continue;
            };
            let ast::Expr::Name(name) = call.func.as_ref() else {
                continue;
            };
            let Some(helper_range) = helpers.get(name.id.as_str()).copied() else {
                continue;
            };
            if helper_range.start() >= c.range.start()
                || !call.arguments.args.is_empty()
                || !call.arguments.keywords.is_empty()
            {
                continue;
            }
            result.push(LinkedSetterSite {
                helper: name.id.to_string(),
                helper_range,
                class: c.name.to_string(),
                class_range: c.range(),
                target: target.id.to_string(),
                store: a.range(),
            });
        }
    }
    result
}
