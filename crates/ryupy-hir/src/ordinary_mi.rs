//! 普通MI定义的有限同模块发布合同；此表只选择冷入口，不替代真实基值/C3验证。
use crate::hir::Name;
use rustc_hash::FxHashSet;
use ryupy_base::TextRange;
use ryupy_syntax::ast;

pub(crate) fn definitions(
    body: &[ast::Stmt],
    globals: &crate::scope::GlobalScope,
) -> FxHashSet<TextRange> {
    let abc_imports = crate::abc_bases::imports(body, &globals.native_exception_modules);
    let definitions = crate::module_definitions::definitions(body);
    let mut names = FxHashSet::<Name>::default();
    let mut selected = FxHashSet::default();
    for _ in 0..=definitions.len() {
        let mut changed = false;
        for statement in &definitions {
            let ast::Stmt::ClassDef(class) = statement else {
                continue;
            };
            let Some(arguments) = &class.arguments else {
                continue;
            };
            let family = arguments.args.len() > 1 || arguments.args.iter().any(|base| {
                matches!(base, ast::Expr::Name(name) if names.contains(&Name::from(name.id.as_str())))
                    || crate::abc_bases::candidate(base, &globals.exception_imports)
                    || crate::abc_bases::candidate(base, &abc_imports)
            });
            if family {
                changed |= selected.insert(class.range);
                names.insert(Name::from(class.name.as_str()));
            }
        }
        if !changed {
            break;
        }
    }
    selected
}

/// NativeAOT 首切：模块直属的序列 ABC 定义及其单层单基子类。
/// 只选准备合同，运行时仍须检查真实基值。排除同名定义、内层作用域和装饰链。
pub fn aot_abc_candidates(body: &[ast::Stmt]) -> Vec<(String, usize)> {
    abc_candidates(body, false)
        .into_iter()
        .map(|(name, count, _)| (name, count))
        .collect()
}

/// 只选择由稳定 from 绑定和同一模块先定义的单基边构成的视图闭图。
/// 结果记录有序的真实根键，不按用户类名、导入包或文件名选择行为。
pub fn native_view_candidates(body: &[ast::Stmt]) -> Vec<(String, usize, String)> {
    abc_candidates(body, true)
}

fn abc_candidates(body: &[ast::Stmt], views: bool) -> Vec<(String, usize, String)> {
    let direct = crate::exception_imports::collect(body, &["collections.abc"]);
    let compat =
        crate::abc_bases::imports(body, &["collections.abc".to_owned()].into_iter().collect());
    let (mut rebound, _) = crate::exception_imports::binding_writes(body);
    rebound.extend(
        crate::imports::collect_all_imports(body, "")
            .into_iter()
            .map(|entry| Name::from(entry.bind.as_str())),
    );
    let mut unique = FxHashSet::default();
    let mut repeated = FxHashSet::default();
    for stmt in crate::module_definitions::definitions(body) {
        if let ast::Stmt::FunctionDef(func) = stmt {
            rebound.insert(Name::from(func.name.as_str()));
        }
        if let ast::Stmt::ClassDef(class) = stmt
            && !unique.insert(class.name.as_str())
        {
            repeated.insert(class.name.as_str());
        }
    }
    // 先冻结全部 from 绑定，才允许首个单根序列定义；此后重新导入可能拿到本模块写回的用户派生类。
    let mut first_root = None;
    let mut roots = FxHashSet::default();
    let mut result = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(class) = stmt else {
            continue;
        };
        let Some(args) = &class.arguments else {
            continue;
        };
        if !class.decorator_list.is_empty()
            || !args.keywords.is_empty()
            || repeated.contains(class.name.as_str())
            || rebound.contains(&Name::from(class.name.as_str()))
        {
            continue;
        }
        let imported = |base: &ast::Expr| {
            let ast::Expr::Name(name) = base else {
                return None;
            };
            let key = Name::from(name.id.as_str());
            direct
                .get(&key)
                .or_else(|| compat.get(&key))?
                .imported_abc(first_root.unwrap_or(name.range.start()))
        };
        if views {
            // 不将兼容 try 中的条件导入或用户命名的同名根提升为真实 ABC。
            let view_root = |expr: &ast::Expr| {
                let ast::Expr::Name(name) = expr else {
                    return None;
                };
                let root = direct
                    .get(&Name::from(name.id.as_str()))?
                    .imported_abc(first_root.unwrap_or(name.range.start()))?;
                matches!(root, "Mapping" | "Set").then_some(root)
            };
            let key = match args.args.as_ref() {
                [ast::Expr::Name(parent)] if roots.contains(parent.id.as_str()) => {
                    format!("local:{}", parent.id)
                }
                [base] => {
                    let Some(root) = view_root(base) else {
                        continue;
                    };
                    format!("abc:{root}")
                }
                [left, right] => {
                    let (Some(a), Some(b)) = (view_root(left), view_root(right)) else {
                        continue;
                    };
                    if a == b {
                        continue;
                    }
                    format!("abc:{a},{b}")
                }
                _ => continue,
            };
            first_root.get_or_insert(class.range.start());
            roots.insert(class.name.as_str());
            result.push((class.name.to_string(), args.args.len(), key));
            continue;
        }
        let allowed = match args.args.as_ref() {
            [base] if matches!(imported(base), Some("Sequence" | "MutableSequence")) => {
                first_root.get_or_insert(class.range.start());
                roots.insert(class.name.as_str());
                true
            }
            [ast::Expr::Name(base)] => roots.contains(base.id.as_str()),
            [first, second] => {
                matches!(
                    imported(first),
                    Some("KeysView" | "ItemsView" | "ValuesView" | "MutableSet")
                ) && imported(second) == Some("Sequence")
            }
            _ => false,
        };
        if allowed {
            result.push((class.name.to_string(), args.args.len(), String::new()));
        }
    }
    result
}

#[cfg(test)]
#[path = "ordinary_mi_tests.rs"]
mod tests;
