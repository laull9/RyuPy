//! NativeAOT 为同一模块直属的普通兄弟菱形和独立根类组合选择冷入口。
//! 计划只给出静态绑定键，运行时另核对本次执行的真实基值、布局及命名空间。
use crate::hir::Name;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_syntax::ast;

fn plain_item(stmt: &ast::Stmt) -> bool {
    let value = |e: &ast::Expr| {
        matches!(
            e,
            ast::Expr::StringLiteral(_)
                | ast::Expr::NumberLiteral(_)
                | ast::Expr::BooleanLiteral(_)
                | ast::Expr::NoneLiteral(_)
        ) || matches!(e, ast::Expr::Name(n) if matches!(n.id.as_str(), "int" | "float" | "str" | "bool"))
    };
    let target = |e: &ast::Expr| matches!(e, ast::Expr::Name(n) if !n.id.starts_with("__"));
    match stmt {
        ast::Stmt::Expr(expr) => matches!(&*expr.value, ast::Expr::StringLiteral(_)),
        ast::Stmt::Pass(_) => true,
        ast::Stmt::Assign(a) => a.targets.len() == 1 && target(&a.targets[0]) && value(&a.value),
        ast::Stmt::AnnAssign(a) => target(&a.target) && a.value.as_deref().is_none_or(value),
        ast::Stmt::FunctionDef(f) => {
            f.decorator_list.is_empty()
                && f.type_params.is_none()
                && !f.is_async
                && (!f.name.starts_with("__")
                    || matches!(f.name.as_str(), "__init__" | "__call__" | "__repr__"))
        }
        _ => false,
    }
}

pub fn aot_sibling_candidates(body: &[ast::Stmt]) -> FxHashMap<String, Vec<String>> {
    let (mut excluded, _) = crate::exception_imports::binding_writes(body);
    excluded.extend(
        crate::imports::collect_all_imports(body, "")
            .into_iter()
            .map(|e| Name::from(e.bind.as_str())),
    );
    let mut seen = FxHashSet::default();
    for stmt in crate::module_definitions::definitions(body) {
        match stmt {
            ast::Stmt::FunctionDef(f) => {
                excluded.insert(Name::from(f.name.as_str()));
            }
            ast::Stmt::ClassDef(c) if !seen.insert(c.name.as_str()) => {
                excluded.insert(Name::from(c.name.as_str()));
            }
            _ => {}
        }
    }
    let mut chain = FxHashMap::<&str, Option<&str>>::default();
    let mut plan = FxHashMap::default();
    for stmt in body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        let name = c.name.as_str();
        if excluded.contains(&Name::from(name))
            || !c.decorator_list.is_empty()
            || c.type_params.is_some()
            || !c.body.iter().all(plain_item)
            || c.arguments.as_ref().is_some_and(|a| !a.keywords.is_empty())
        {
            continue;
        }
        let bases = c.arguments.as_ref().map_or(&[][..], |a| a.args.as_ref());
        // 只有已遇到、未重绑的不同隐式 object 根可组成此族；不从名称推断运行时身份。
        if bases.len() >= 2 {
            let roots: Option<Vec<&str>> = bases
                .iter()
                .map(|base| match base {
                    ast::Expr::Name(n) if chain.get(n.id.as_str()) == Some(&None) => {
                        Some(n.id.as_str())
                    }
                    _ => None,
                })
                .collect();
            if let Some(roots) = roots
                && roots.iter().copied().collect::<FxHashSet<_>>().len() == roots.len()
            {
                for root in &roots {
                    plan.insert((*root).to_owned(), Vec::new());
                }
                plan.insert(
                    name.to_owned(),
                    roots.into_iter().map(str::to_owned).collect(),
                );
                continue;
            }
        }
        match bases {
            [] => {
                chain.insert(name, None);
            }
            [ast::Expr::Name(parent)] if chain.contains_key(parent.id.as_str()) => {
                chain.insert(name, Some(parent.id.as_str()));
            }
            [ast::Expr::Name(a), ast::Expr::Name(b)] => {
                let (left, right) = (a.id.as_str(), b.id.as_str());
                let Some(&Some(shared)) = chain.get(left) else {
                    continue;
                };
                if left == right || chain.get(right) != Some(&Some(shared)) {
                    continue;
                }
                let root = chain[shared];
                if root.is_some_and(|top| chain[top].is_some()) {
                    continue;
                }
                for key in [Some(left), Some(right), Some(shared), root]
                    .into_iter()
                    .flatten()
                {
                    plan.insert(
                        key.to_owned(),
                        chain[key].into_iter().map(str::to_owned).collect(),
                    );
                }
                plan.insert(name.to_owned(), vec![left.to_owned(), right.to_owned()]);
            }
            _ => {}
        }
    }
    plan
}
