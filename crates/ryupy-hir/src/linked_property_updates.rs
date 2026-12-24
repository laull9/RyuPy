//! 既有普通类的有序同名property setter；只记录静态候选，不凭装饰器短名签发身份。
use crate::hir::Name;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;
use std::collections::BTreeMap;

#[derive(Debug, Clone)]
pub struct LinkedPropertyUpdate {
    pub key: String,
    pub initial: TextRange,
    pub previous: TextRange,
    pub range: TextRange,
}
#[derive(Debug, Clone)]
pub struct LinkedPropertyAlias {
    pub key: String,
    pub target: String,
    pub origin: String,
    pub generation: TextRange,
    pub range: TextRange,
}
#[derive(Debug, Clone)]
pub struct LinkedPropertyPlan {
    pub class: String,
    pub class_range: TextRange,
    pub updates: Vec<LinkedPropertyUpdate>,
    pub aliases: Vec<LinkedPropertyAlias>,
}

#[derive(Clone, Copy)]
struct RawProperty<'a> {
    origin: &'a str,
    initial: TextRange,
    current: TextRange,
}

fn scan(c: &ast::StmtClassDef, property_name: impl Fn(&str) -> bool) -> Option<LinkedPropertyPlan> {
    // 没有同名setter语法的类完全走原路径。
    if !c.body.iter().any(|stmt| matches!(stmt, ast::Stmt::FunctionDef(f)
        if matches!(f.decorator_list.as_slice(), [d] if matches!(&d.expression,ast::Expr::Attribute(a) if a.attr.as_str()=="setter")))) {
        return None;
    }
    let mut known = FxHashSet::default();
    let mut properties = FxHashMap::<&str, RawProperty<'_>>::default();
    let mut updates = Vec::new();
    let mut aliases = Vec::new();
    for item in &c.body {
        match item {
            ast::Stmt::FunctionDef(f) => {
                let target = f.name.as_str();
                let decorator = match f.decorator_list.as_slice() {
                    [d] => Some(&d.expression),
                    _ => None,
                };
                let value = match decorator {
                    Some(ast::Expr::Name(n))
                        if !target.starts_with("__")
                            && !known.contains(n.id.as_str())
                            && property_name(n.id.as_str()) =>
                    {
                        Some(RawProperty {
                            origin: target,
                            initial: f.range(),
                            current: f.range(),
                        })
                    }
                    Some(ast::Expr::Attribute(a))
                        if !target.starts_with("__") && a.attr.as_str() == "setter" =>
                    {
                        let ast::Expr::Name(n) = a.value.as_ref() else {
                            return None;
                        };
                        if n.id.as_str() != target {
                            return None;
                        }
                        let prior = properties.get(target).copied()?;
                        if prior.origin != target {
                            return None;
                        }
                        updates.push(LinkedPropertyUpdate {
                            key: target.to_owned(),
                            initial: prior.initial,
                            previous: prior.current,
                            range: f.range(),
                        });
                        Some(RawProperty {
                            current: f.range(),
                            ..prior
                        })
                    }
                    _ => None,
                };
                known.insert(target);
                if let Some(value) = value {
                    properties.insert(target, value);
                } else {
                    properties.remove(target);
                }
            }
            ast::Stmt::Assign(a) => {
                let [ast::Expr::Name(n)] = a.targets.as_slice() else {
                    return None;
                };
                let target = n.id.as_str();
                if let ast::Expr::Name(source) = a.value.as_ref()
                    && let Some(value) = properties.get(source.id.as_str()).copied()
                {
                    aliases.push(LinkedPropertyAlias {
                        key: source.id.to_string(),
                        target: target.to_owned(),
                        origin: value.origin.to_owned(),
                        generation: value.current,
                        range: a.range(),
                    });
                    properties.insert(target, value);
                } else {
                    properties.remove(target);
                }
                known.insert(target);
            }
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(e.value.as_ref(), ast::Expr::StringLiteral(_)) => {}
            _ => return None,
        }
    }
    if updates.is_empty() {
        return None;
    }
    aliases.retain(|a| updates.iter().any(|u| u.key == a.origin));
    Some(LinkedPropertyPlan {
        class: c.name.to_string(),
        class_range: c.range(),
        updates,
        aliases,
    })
}

// 同一真实模块按源码顺序确认候选装饰器的来源；普通内建候选还需冷运行时检查。
// 单一直接绝对builtins具名别名可用，未知同名写入/定义/导入/局部遮蔽无权限。
pub(super) fn plans(package: &str, body: &[ast::Stmt]) -> FxHashMap<TextRange, LinkedPropertyPlan> {
    if super::has_open_bindings(body) {
        return FxHashMap::default();
    }
    let excluded = super::unstable_bindings(package, body);
    if excluded.contains(&Name::from("__builtins__")) {
        return FxHashMap::default();
    }
    let declared: FxHashSet<_> = crate::module_definitions::definitions(body)
        .into_iter()
        .filter_map(|stmt| match stmt {
            ast::Stmt::FunctionDef(f) => Some(f.name.as_str()),
            ast::Stmt::ClassDef(c) => Some(c.name.as_str()),
            _ => None,
        })
        .collect();
    let imported: FxHashSet<_> = crate::imports::collect_imports(body, package)
        .into_iter()
        .map(|r| r.bind)
        .collect();
    let mut prior = FxHashSet::default();
    let mut result = FxHashMap::default();
    for stmt in body {
        if let ast::Stmt::ImportFrom(i) = stmt
            && i.level == 0
            && i.module.as_ref().is_some_and(|m| m.as_str() == "builtins")
        {
            for r in crate::imports::collect_imports(std::slice::from_ref(stmt), package) {
                if r.name.as_deref() == Some("property")
                    && !excluded.contains(&Name::from(r.bind.as_str()))
                    && !declared.contains(r.bind.as_str())
                {
                    prior.insert(r.bind);
                }
            }
        }
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        if let Some(plan) = scan(c, |key| {
            !excluded.contains(&Name::from(key))
                && !declared.contains(key)
                && (prior.contains(key) || key == "property" && !imported.contains(key))
        }) {
            result.insert(c.range(), plan);
        }
    }
    result
}

pub fn linked_property_sites(
    package: &str,
    body: &[ast::Stmt],
    family: &BTreeMap<String, String>,
) -> Vec<LinkedPropertyPlan> {
    let mut result: Vec<_> = plans(package, body)
        .into_values()
        .filter(|p| {
            family
                .get(&p.class)
                .is_some_and(|s| s.starts_with("@linked:@live:"))
        })
        .collect();
    result.sort_by_key(|p| p.class_range.start());
    result
}
