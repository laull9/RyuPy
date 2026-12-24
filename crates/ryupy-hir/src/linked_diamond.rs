//! 跨模块普通菱形：仅模块直属普通声明和在此前唯一绑定的 from 导入。
//! 输出只描述静态出处，不能凭模块名或类名在运行时签发权限。
pub use crate::aot_view_layout::LinkedCachedSite;
use crate::hir::Name;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;

#[path = "linked_setter_helpers.rs"]
mod setter_helpers;
pub use setter_helpers::{LinkedSetterSite, linked_setter_sites};
#[path = "linked_property_updates.rs"]
mod property_updates;
pub use property_updates::{
    LinkedPropertyAlias, LinkedPropertyPlan, LinkedPropertyUpdate, linked_property_sites,
};

/// 编译器各阶段共用的普通图直接父数上限；原生冷入口另核 ABI。
pub const ORDINARY_GRAPH_BASE_LIMIT: usize = 8;

pub fn linked_ordinary_candidates(
    package: &str,
    body: &[ast::Stmt],
) -> Vec<(String, Vec<(String, String)>)> {
    candidates(package, body, false, None, true)
}

/// 默认能力只接受隐式字典布局：不把装饰类/自定义槽/描述符或带定义期副作用的签名升格。
pub fn static_linked_candidates(
    package: &str,
    body: &[ast::Stmt],
) -> Vec<(String, Vec<(String, String)>)> {
    candidates(package, body, true, None, true)
}

/// 仍需运行时当前执行与冻结对象证明。此前合格的本地类只可用于父边，不能为任意类域值背书。
pub fn linked_graph_candidates(
    module: &str,
    package: &str,
    body: &[ast::Stmt],
) -> Vec<(String, Vec<(String, String)>)> {
    candidates(package, body, true, Some(module), true)
}

/// 入口仅复用既有普通命名空间证明的同源码父边。不选外部类体值、直接词法类 cell 读取。
/// 方法体中已支持的零参数 super() 不因此受限；未知协议仍不签发。
pub fn entry_local_graph_candidates(
    module: &str,
    package: &str,
    body: &[ast::Stmt],
) -> Vec<(String, Vec<(String, String)>)> {
    use ryupy_syntax::ast::visitor::{Visitor, walk_expr};
    #[derive(Default)]
    struct DirectClassRead(bool);
    impl<'a> Visitor<'a> for DirectClassRead {
        fn visit_expr(&mut self, expr: &'a ast::Expr) {
            if matches!(expr, ast::Expr::Name(n) if n.id.as_str() == "__class__") {
                self.0 = true;
            }
            walk_expr(self, expr);
        }
    }
    let unproved: FxHashSet<_> = body
        .iter()
        .filter_map(|stmt| {
            let ast::Stmt::ClassDef(c) = stmt else {
                return None;
            };
            let mut reads = DirectClassRead::default();
            reads.visit_body(&c.body);
            reads.0.then_some(c.name.as_str())
        })
        .collect();
    candidates(package, body, true, Some(module), false)
        .into_iter()
        .filter(|(name, parents)| {
            !unproved.contains(name.as_str()) && parents.iter().all(|(owner, _)| owner == module)
        })
        .collect()
}

/// 仅从模块直属的绝对导入标出候选键；它不是对象证明，仍须按源码顺序验证绑定并在执行时核对。
pub fn linked_cached_aliases(body: &[ast::Stmt]) -> FxHashSet<&str> {
    let mut names = FxHashSet::default();
    for stmt in body {
        if let ast::Stmt::ImportFrom(import) = stmt
            && import.level == 0
            && import
                .module
                .as_ref()
                .is_some_and(|m| m.as_str() == "functools")
        {
            for alias in &import.names {
                if alias.name.as_str() == "cached_property" {
                    let key = alias.asname.as_ref().unwrap_or(&alias.name).as_str();
                    if !is_descriptor(key) {
                        names.insert(key);
                    }
                }
            }
        }
    }
    names
}

#[derive(Debug, Clone)]
pub struct LinkedCombinedPlan {
    pub class: String,
    pub class_range: TextRange,
    pub cached: Vec<LinkedCachedSite>,
}

// 同源候选的前序导入识别与普通 eligibility 共用；不将静态缓存标签当真实对象权限。
fn is_cache_alias(
    key: &str,
    cached: &FxHashSet<&str>,
    aliases: &FxHashMap<String, (String, String)>,
) -> bool {
    cached.contains(key)
        && aliases
            .get(key)
            .is_some_and(|(m, n)| m == "functools" && n == "cached_property")
}

pub fn linked_combined_protocol_sites(
    package: &str,
    body: &[ast::Stmt],
    family: &std::collections::BTreeMap<String, String>,
) -> Vec<LinkedCombinedPlan> {
    if has_open_bindings(body) {
        return vec![];
    }
    let excluded = unstable_bindings(package, body);
    if excluded.contains(&Name::from("__builtins__")) {
        return vec![];
    }
    let property = property_updates::plans(package, body);
    if property.is_empty() {
        return vec![];
    }
    let helpers = linked_setter_sites(package, body, family);
    if helpers.is_empty() {
        return vec![];
    }
    let cached = linked_cached_aliases(body);
    let mut aliases = FxHashMap::default();
    let mut result = Vec::new();
    for stmt in body {
        if matches!(stmt, ast::Stmt::ImportFrom(_)) {
            for request in crate::imports::collect_imports(std::slice::from_ref(stmt), package) {
                if let Some(original) = request.name
                    && !excluded.contains(&Name::from(request.bind.as_str()))
                {
                    aliases.insert(request.bind, (request.module, original));
                }
            }
            continue;
        }
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        if !family
            .get(c.name.as_str())
            .is_some_and(|p| p.starts_with("@linked:@live:"))
            || !property.contains_key(&c.range())
            || !helpers.iter().any(|site| site.class_range == c.range())
        {
            continue;
        }
        if let Some(sites) = crate::aot_view_layout::combined_cache_sites(c, |key| {
            is_cache_alias(key, &cached, &aliases)
        }) && !sites.is_empty()
        {
            result.push(LinkedCombinedPlan {
                class: c.name.to_string(),
                class_range: c.range(),
                cached: sites,
            });
        }
    }
    result
}

/// 只为此前真实唯一的简单绝对模块导入提供属性父边线索。最终对象另核。
fn qualified_modules(
    package: &str,
    body: &[ast::Stmt],
    excluded: &FxHashSet<Name>,
) -> FxHashMap<String, String> {
    body.iter()
        .filter(|s| matches!(s, ast::Stmt::Import(_)))
        .flat_map(|s| crate::imports::collect_imports(std::slice::from_ref(s), package))
        .filter(|r| {
            r.name.is_none()
                && !r.bind_root
                && !r.module.contains('.')
                && !excluded.contains(&Name::from(r.bind.as_str()))
        })
        .map(|r| (r.bind, r.module))
        .collect()
}

pub fn linked_qualified_base_sites(
    package: &str,
    body: &[ast::Stmt],
    family: &std::collections::BTreeMap<String, String>,
) -> Vec<(ryupy_base::TextRange, String, String, String)> {
    if !body.iter().any(|stmt|matches!(stmt,ast::Stmt::ClassDef(c) if family.get(c.name.as_str()).is_some_and(|p|p.starts_with("@linked:@live:")) && c.arguments.as_ref().is_some_and(|a|a.args.iter().any(|e|matches!(e,ast::Expr::Attribute(_)))))) { return vec![]; }
    let qualified = qualified_modules(package, body, &unstable_bindings(package, body));
    let mut prior = FxHashSet::default();
    let mut result = vec![];
    for stmt in body {
        if matches!(stmt, ast::Stmt::Import(_)) {
            for req in crate::imports::collect_imports(std::slice::from_ref(stmt), package) {
                if qualified.contains_key(&req.bind) {
                    prior.insert(req.bind);
                }
            }
        }
        if let ast::Stmt::ClassDef(c) = stmt
            && family
                .get(c.name.as_str())
                .is_some_and(|p| p.starts_with("@linked:@live:"))
            && let Some(args) = &c.arguments
        {
            for expr in &args.args {
                if let ast::Expr::Attribute(a) = expr
                    && let ast::Expr::Name(n) = a.value.as_ref()
                    && prior.contains(n.id.as_str())
                    && let Some(module) = qualified.get(n.id.as_str())
                {
                    result.push((
                        a.range,
                        n.id.to_string(),
                        module.clone(),
                        a.attr.to_string(),
                    ));
                }
            }
        }
    }
    result
}

fn candidates(
    package: &str,
    body: &[ast::Stmt],
    plain: bool,
    local_module: Option<&str>,
    external_values: bool,
) -> Vec<(String, Vec<(String, String)>)> {
    if has_open_bindings(body) {
        return vec![];
    }
    let excluded = unstable_bindings(package, body);
    let setters = if plain && local_module.is_some() {
        setter_helpers::helpers(body, &excluded)
    } else {
        FxHashMap::default()
    };
    let property_plans = if plain && local_module.is_some() {
        property_updates::plans(package, body)
    } else {
        FxHashMap::default()
    };
    let cached = linked_cached_aliases(body);
    let stable_builtins = !excluded.contains(&Name::from("__builtins__"));
    let postponed = local_module.is_some() && crate::future_imports::annotations(body);
    let mut locals = FxHashSet::default();
    let modules = if local_module.is_some() {
        qualified_modules(package, body, &excluded)
    } else {
        FxHashMap::default()
    };
    let mut imported_modules = FxHashSet::default();
    let mut aliases = FxHashMap::default();
    let mut result = Vec::new();
    for stmt in body {
        if local_module.is_some() && matches!(stmt, ast::Stmt::Import(_)) {
            for r in crate::imports::collect_imports(std::slice::from_ref(stmt), package) {
                if modules.contains_key(&r.bind) {
                    imported_modules.insert(r.bind);
                }
            }
            continue;
        }
        if matches!(stmt, ast::Stmt::ImportFrom(_)) {
            for request in crate::imports::collect_imports(std::slice::from_ref(stmt), package) {
                if let Some(original) = request.name
                    && !excluded.contains(&Name::from(request.bind.as_str()))
                {
                    aliases.insert(request.bind, (request.module, original));
                }
            }
            continue;
        }
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        if excluded.contains(&Name::from(c.name.as_str()))
            || (plain
                && !crate::aot_view_layout::plain_dictionary_class_with_setters(
                    c,
                    postponed,
                    |key| {
                        if !stable_builtins {
                            return None;
                        }
                        if is_descriptor(key)
                            || aliases
                                .get(key)
                                .is_some_and(|(m, n)| m == "builtins" && is_descriptor(n))
                        {
                            Some(false)
                        } else if is_cache_alias(key, &cached, &aliases) {
                            Some(true)
                        } else {
                            None
                        }
                    },
                    |key| {
                        external_values
                            && stable_builtins
                            && !key.starts_with("__")
                            && !excluded.contains(&Name::from(key))
                            && (aliases.contains_key(key)
                                || crate::scope::resolve_builtin(key).is_some())
                    },
                    |key| {
                        setters
                            .get(key)
                            .is_some_and(|range| range.start() < c.range.start())
                    },
                    property_plans
                        .get(&c.range)
                        .map_or(&[], |plan| plan.updates.as_slice()),
                ))
            || !c.decorator_list.is_empty()
            || c.type_params.is_some()
            || c.arguments.as_ref().is_some_and(|a| {
                !a.keywords.is_empty()
                    || a.args.len()
                        > if local_module.is_some() {
                            ORDINARY_GRAPH_BASE_LIMIT
                        } else {
                            2
                        }
            })
        {
            continue;
        }
        let args = c.arguments.as_ref().map_or(&[][..], |a| a.args.as_ref());
        let Some(parents) = args
            .iter()
            .map(|base| {
                if local_module.is_some()
                    && let ast::Expr::Attribute(a) = base
                    && let ast::Expr::Name(n) = a.value.as_ref()
                    && imported_modules.contains(n.id.as_str())
                    && !a.attr.starts_with("__")
                {
                    return Some((modules.get(n.id.as_str())?.clone(), a.attr.to_string()));
                }
                let ast::Expr::Name(id) = base else {
                    return None;
                };
                let name = id.id.as_str();
                aliases.get(name).cloned().or_else(|| {
                    local_module
                        .filter(|_| locals.contains(name))
                        .map(|module| (module.to_owned(), name.to_owned()))
                })
            })
            .collect::<Option<Vec<_>>>()
        else {
            continue;
        };
        // 两个不同源名字声称同一键仍沿用原拒绝；重复同一冻结表达式交给真正 C3 报错。
        if local_module.is_some() {
            let repeated_alias = args.iter().enumerate().any(|(i, base)| {
                args[..i].iter().enumerate().any(|(j, previous)| {
                    parents[j] == parents[i]
                        && matches!((previous,base),
                        (ast::Expr::Name(first),ast::Expr::Name(second)) if first.id != second.id)
                })
            });
            if repeated_alias {
                continue;
            }
            locals.insert(c.name.to_string());
        }
        result.push((c.name.to_string(), parents));
    }
    result
}

fn is_descriptor(key: &str) -> bool {
    matches!(key, "staticmethod" | "classmethod" | "property")
}

fn unstable_bindings(package: &str, body: &[ast::Stmt]) -> FxHashSet<Name> {
    let (mut excluded, _) = crate::exception_imports::binding_writes(body);
    let mut declared = FxHashSet::default();
    for stmt in crate::module_definitions::definitions(body) {
        let name = match stmt {
            ast::Stmt::ClassDef(c) => c.name.as_str(),
            ast::Stmt::FunctionDef(f) => f.name.as_str(),
            _ => continue,
        };
        if !declared.insert(name) {
            excluded.insert(Name::from(name));
        }
    }
    let mut imports = FxHashSet::default();
    for request in crate::imports::collect_imports(body, package) {
        if declared.contains(request.bind.as_str()) || !imports.insert(request.bind.clone()) {
            excluded.insert(Name::from(request.bind.as_str()));
        }
    }
    excluded
}

// 模块星号导入不出现在 collect_imports 的命名请求中；别名证明不能忽略此写入路径。
pub(crate) fn has_open_bindings(body: &[ast::Stmt]) -> bool {
    use ryupy_syntax::ast::visitor::{Visitor, walk_stmt};
    struct Open(bool);
    impl<'a> Visitor<'a> for Open {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            match stmt {
                ast::Stmt::ImportFrom(i) if i.names.iter().any(|n| n.name.as_str() == "*") => {
                    self.0 = true
                }
                ast::Stmt::FunctionDef(_) | ast::Stmt::ClassDef(_) => {}
                _ => walk_stmt(self, stmt),
            }
        }
    }
    let mut open = Open(false);
    for stmt in body {
        open.visit_stmt(stmt);
    }
    open.0
}

// 与跨模块菱形共用稳定性证明，权限分开；仅限声明非空字面量元组的普通根和直接本地子链。
// 不改变无槽后代、空槽、描述符、专用布局、动态 type 与装饰型类的旧 lowering。
pub fn declared_slot_candidates(
    package: &str,
    body: &[ast::Stmt],
) -> Vec<(String, Option<String>)> {
    if has_open_bindings(body) {
        return Vec::new();
    }
    let excluded = unstable_bindings(package, body);
    let mut accepted = FxHashSet::default();
    let mut result = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        if excluded.contains(&Name::from(c.name.as_str()))
            || !c.decorator_list.is_empty()
            || c.type_params.is_some()
            || c.arguments.as_ref().is_some_and(|a| !a.keywords.is_empty())
        {
            continue;
        }
        let parent = match c.arguments.as_ref().map_or(&[][..], |a| a.args.as_ref()) {
            [] => None,
            [ast::Expr::Name(id)] if accepted.contains(id.id.as_str()) => Some(id.id.to_string()),
            _ => continue,
        };
        let mut slots = false;
        if !c.body.iter().all(|s| match s {
            ast::Stmt::Expr(expr) => matches!(&*expr.value, ast::Expr::StringLiteral(_)),
            ast::Stmt::Pass(_) => true,
            ast::Stmt::Assign(a) if !slots
                && matches!(a.targets.as_slice(), [ast::Expr::Name(n)] if n.id.as_str()=="__slots__")
                && matches!(&*a.value, ast::Expr::Tuple(t) if !t.elts.is_empty()
                    && t.elts.iter().all(|e|matches!(e, ast::Expr::StringLiteral(_)))) => {
                slots = true;
                true
            },
            ast::Stmt::FunctionDef(f) => f.decorator_list.is_empty()
                && f.type_params.is_none() && !f.is_async
                && !matches!(f.name.as_str(), "__slots__" | "__new__" | "__init_subclass__"
                | "__class_getitem__" | "__mro_entries__" | "__prepare__" | "__set_name__"
                | "__getattribute__" | "__setattr__" | "__delattr__"),
            _ => false,
        }) || !slots {
            continue;
        }
        accepted.insert(c.name.as_str());
        result.push((c.name.to_string(), parent));
    }
    result
}

#[cfg(test)]
mod descriptor_tests {
    use super::*;
    #[test]
    fn name_only_descriptor_sites_remain_distinct_from_arbitrary_and_private_expressions() {
        for (preamble, decorator, yes) in [
            ("", "@property", true),
            ("from builtins import staticmethod as wrap\n", "@wrap", true),
            ("from helpers import staticmethod as wrap\n", "@wrap", false),
            (
                "from builtins import staticmethod as __wrap\n",
                "@__wrap",
                false,
            ),
            ("__builtins__={}\n", "@classmethod", false),
            (
                "from functools import cached_property as memo\n",
                "@memo",
                true,
            ),
            (
                "from functools import cached_property\n",
                "@cached_property",
                true,
            ),
            (
                "from .functools import cached_property as memo\n",
                "@memo",
                false,
            ),
            (
                "from other import cached_property as memo\n",
                "@memo",
                false,
            ),
            (
                "from functools import cached_property as __memo\n",
                "@__memo",
                false,
            ),
            ("", "@classmethod()", false),
            ("", "@staticmethod\n    @property", false),
        ] {
            let source =
                format!("{preamble}class Owner:\n    {decorator}\n    def value(self): return 2\n");
            let mut files = ryupy_base::SourceDb::default();
            let file = files.add("m.py", source.as_str());
            let (parsed, diags) = ryupy_syntax::parse(file, &source);
            assert!(diags.is_empty(), "{diags:?}");
            assert_eq!(
                !static_linked_candidates("", &parsed.module.body).is_empty(),
                yes,
                "{source}"
            );
        }
    }

    #[test]
    fn composed_protocol_requires_actual_prior_cache_and_preserves_shadow_boundaries() {
        let prefix = "class Helper:\n    def __set__(self, obj, value): obj.raw=value\n";
        let property = "    @property\n    def value(self): return self.raw\n    @value.setter\n    def value(self,x): self.raw=x\n";
        for (before, extra, after, supported) in [
            (
                "from functools import cached_property as memo\n",
                "    @memo\n    def summary(self): return self.raw\n    field=Helper()\n",
                "",
                true,
            ),
            (
                "from functools import cached_property as memo\n",
                "    @memo\n    def summary(self): return self.raw\n",
                "",
                false,
            ),
            ("", "    field=Helper()\n", "", false),
            (
                "from functools import cached_property as memo\n",
                "    memo=1\n    @memo\n    def summary(self): return self.raw\n    field=Helper()\n",
                "",
                false,
            ),
            (
                "from functools import cached_property as memo\nmemo=staticmethod\n",
                "    @memo\n    def summary(self): return self.raw\n    field=Helper()\n",
                "",
                false,
            ),
            (
                "",
                "    @memo\n    def summary(self): return self.raw\n    field=Helper()\n",
                "from functools import cached_property as memo\n",
                false,
            ),
            (
                "from functools import cached_property as memo\n",
                "    @memo\n    def summary(self): return self.raw\n    alias=summary\n    field=Helper()\n",
                "",
                false,
            ),
            (
                "from functools import cached_property as memo\n",
                "    @memo\n    def summary(self): return self.raw\n    __slots__=()\n    field=Helper()\n",
                "",
                false,
            ),
        ] {
            let source = format!(
                "{before}{prefix}class Root:\n{property}{extra}{after}class Peer: pass\nclass Both(Root,Peer): pass\n"
            );
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("shapes.py", source.as_str());
            let (parsed, ds) = ryupy_syntax::parse(file, &source);
            assert!(ds.is_empty(), "{ds:?}");
            let candidates = linked_graph_candidates("shapes", "", &parsed.module.body);
            assert_eq!(
                candidates.iter().any(|(name, _)| name == "Root"),
                supported,
                "{source}"
            );
            let family = std::collections::BTreeMap::from([(
                "Root".to_owned(),
                "@linked:@live:shapes#Root".to_owned(),
            )]);
            let combined = linked_combined_protocol_sites("", &parsed.module.body, &family);
            if supported {
                assert_eq!(combined.len(), 1);
                assert_eq!(combined[0].cached.len(), 1);
                assert_eq!(combined[0].cached[0].alias, "memo");
            } else if !extra.contains("field=Helper()") {
                assert!(combined.is_empty(), "unowned combined cache plan: {source}");
            }
        }
    }

    #[test]
    fn cached_descriptor_only_rejects_second_store_of_the_same_instance_before_set_name() {
        for (method, yes) in [("memo", false), ("property", true)] {
            let source = format!(
                "from functools import cached_property as memo\nclass T:\n    @{method}\n    def first(self): return self\n    second=first\n"
            );
            let mut files = ryupy_base::SourceDb::default();
            let file = files.add("m.py", source.as_str());
            let (parsed, diags) = ryupy_syntax::parse(file, &source);
            assert!(diags.is_empty(), "{diags:?}");
            assert_eq!(
                !static_linked_candidates("", &parsed.module.body).is_empty(),
                yes,
                "{source}"
            );
        }
    }

    #[test]
    fn external_class_value_requires_a_prior_stable_binding_or_known_builtin() {
        for (before, body, after, yes) in [
            (
                "from lib import select as choose\n",
                "f=choose\n    alias=f",
                "",
                true,
            ),
            ("", "f=dict\n    alias=f", "", true),
            ("", "f=choose", "from lib import select as choose\n", false),
            (
                "from lib import select as choose\nchoose=1\n",
                "f=choose",
                "",
                false,
            ),
            ("__builtins__={}\n", "f=dict", "", false),
            (
                "from lib import select as __choose\n",
                "f=__choose",
                "",
                false,
            ),
            (
                "from lib import select as choose\n",
                "f=choose()",
                "",
                false,
            ),
        ] {
            let source = format!("{before}class T:\n    {body}\n{after}");
            let mut files = ryupy_base::SourceDb::default();
            let file = files.add("m.py", source.as_str());
            let (parsed, diags) = ryupy_syntax::parse(file, &source);
            assert!(diags.is_empty(), "{diags:?}");
            assert_eq!(
                !static_linked_candidates("", &parsed.module.body).is_empty(),
                yes,
                "{source}"
            );
        }
    }
}

#[cfg(test)]
mod postponed_signatures {
    use super::*;
    #[test]
    fn only_true_future_and_existing_canonical_annotation_subset_qualify() {
        for (front, annot, expected) in [
            (
                "from __future__ import annotations\n",
                "x: int, y: list[Missing] | None = None",
                true,
            ),
            (
                "'module'\nfrom __future__ import annotations as saved\n",
                "x: Unknown",
                true,
            ),
            ("", "x: int", false),
            ("import __future__\n", "x: int", false),
            (
                "from __future__ import annotations\n",
                "x: factory()",
                false,
            ),
            ("from __future__ import annotations\n", "x: 0.25", false),
        ] {
            let src =
                format!("{front}class Base:\n    def f(self,{annot})->Unknown: return self\n");
            let mut db = ryupy_base::SourceDb::default();
            let id = db.add("file.py", &src);
            let (parsed, diags) = ryupy_syntax::parse(id, &src);
            assert!(diags.is_empty());
            assert_eq!(
                linked_graph_candidates("file", "", &parsed.module.body).len() == 1,
                expected,
                "{src}"
            );
            assert!(static_linked_candidates("", &parsed.module.body).is_empty());
        }
    }
}
