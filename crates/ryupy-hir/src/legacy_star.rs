//! 只为原生 Legacy 普通源码叶子规划星号导入；真实值与模块初始化一律留到语句执行时。
#[cfg(test)]
mod annotation_flow_tests;
mod flow;
mod flow_alias;
#[cfg(test)]
mod flow_alias_tests;
pub(crate) use flow_alias::validate_slots as validate_flow_alias_slots;
pub use flow_alias::{PackageFlowEdge, has_flow_alias_conflicts, package_flow_edges};
mod instance;
mod leaf;
pub use flow::plan_deletion;
pub use leaf::{plan, plan_annotated, plan_composed};
mod ordered;
pub use instance::{instance_edge, stable_instance_edge};
pub use ordered::{ordered_instance_edges, ordered_with_publication, prove_ordered_sites};
mod overlap;
mod self_read;

use std::collections::{BTreeMap, BTreeSet};

use crate::hir::{ModuleVar, ModuleVarId, Name};
use crate::scope::GlobalScope;
use la_arena::Arena;
use rustc_hash::FxHashMap;
use ryupy_base::TextRange;
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast;

#[derive(Debug, Clone)]
pub struct StarExports {
    instance: Option<(String, TextRange, ryupy_base::StableStarRole)>,
    direct: overlap::Imports,
    pub(crate) facade: bool,
    // 新的确定性分支必须由真实逐次发布收据复核，不借用旧静态叶子的路径。
    pub(crate) flow: bool,
    // 仅新增普通隐藏dunder资格的来源及其组合边需要保留协议写入守卫。
    pub(crate) hidden_flow: bool,
    // 新模式必须有真实急切注解或已认证依赖；不能退回旧 flow/hidden ABI。
    pub(crate) annotation_flow: bool,
    pub(crate) own_eager_annotations: bool,
    pub(crate) deletion_flow: bool,
    pub(crate) deleted_public: BTreeSet<String>,
    // 语法声明但所有成功路径未写入的精确公开槽；真实外部写入仍会记账。
    pub(crate) unpublished_annotations: BTreeSet<String>,
    pub(crate) explicit: bool,
    pub(crate) names: Vec<String>,
}

pub type Leaves = BTreeMap<String, StarExports>;

impl StarExports {
    pub fn requires_flow(&self) -> bool {
        self.flow
    }

    pub fn requires_annotation_flow(&self) -> bool {
        self.annotation_flow
    }
    pub fn requires_deletion_flow(&self) -> bool {
        self.deletion_flow
    }
}

/// 只考虑模块体直属语句，绝不把非法局部导入变成合法导入。
pub fn edges<'a>(
    parsed: &'a ParsedModule,
    package: &'a str,
) -> impl Iterator<Item = (TextRange, String)> + 'a {
    parsed.module.body.iter().filter_map(move |stmt| {
        let ast::Stmt::ImportFrom(from) = stmt else {
            return None;
        };
        if !matches!(&from.names[..], [a] if a.name.as_str()=="*") {
            return None;
        }
        crate::imports::absolute_module(
            from.module.as_ref().map(|n| n.as_str()),
            from.level,
            package,
        )
        .map(|name| (from.range, name))
    })
}

// 这些聚合函数有稳定的一等内建对象，且不需要语法特判。只开放受发布日志保护的
// 包候选；叶子显式/隐式导出、异常类、类型和其它特殊内建仍遵守原边界。
fn reducer(name: &str) -> bool {
    matches!(
        crate::scope::resolve_builtin(name),
        Some(crate::Builtin::Dynamic(
            "all" | "any" | "sum" | "min" | "max"
        ))
    )
}

fn allowed(name: &str) -> bool {
    !name.starts_with("__")
        && !name.is_empty()
        && !name.as_bytes()[0].is_ascii_digit()
        && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
        && crate::scope::resolve_builtin(name).is_none()
        && !crate::unresolved_globals::unsupported_builtin(name)
        && !matches!(name, "True" | "False" | "None" | "NotImplemented")
}

fn literal(value: &ast::Expr) -> Option<Vec<String>> {
    let elements = match value {
        ast::Expr::List(list) => &list.elts,
        ast::Expr::Tuple(tuple) => &tuple.elts,
        _ => return None,
    };
    elements
        .iter()
        .map(|e| match e {
            ast::Expr::StringLiteral(s) => Some(s.value.to_str().to_owned()),
            _ => None,
        })
        .collect()
}

/// 纯导入包：只给目标预留候选槽，不用图顺序或语法顺序猜测子模块何时挂接。
/// 只组合已认证的直系子包或显式叶子。兄弟、祖先、自身包边均不参与证明。
pub fn facade(
    parsed: &ParsedModule,
    package: &str,
    leaves: &Leaves,
    users: &BTreeSet<String>,
) -> Option<StarExports> {
    let mut names = BTreeSet::new();
    let mut imported = false;
    // 包的显式名单只筛选已由直属导入绑定的名字，不能靠子模块候选或 fromlist 补齐。
    let (body, exports) = match parsed.module.body.as_slice() {
        [body @ .., ast::Stmt::Assign(a)] if matches!(&a.targets[..], [ast::Expr::Name(n)] if n.id.as_str() == "__all__") => {
            (body, Some(literal(&a.value)?))
        }
        body => (body, None),
    };
    for (index, stmt) in body.iter().enumerate() {
        if index == 0
            && matches!(stmt, ast::Stmt::Expr(e) if matches!(&*e.value,ast::Expr::StringLiteral(_)))
        {
            continue;
        }
        let ast::Stmt::ImportFrom(i) = stmt else {
            return None;
        };
        let source = crate::imports::absolute_module(
            i.module.as_ref().map(|n| n.as_str()),
            i.level,
            package,
        )?;
        let direct = source
            .rsplit_once('.')
            .is_some_and(|(parent, _)| parent == package);
        if source == "__future__" || (exports.is_some() && (!direct || !users.contains(&source))) {
            return None;
        }
        imported = true;
        for a in &i.names {
            if a.name.as_str() == "*" {
                let dependency = leaves.get(&source)?;
                // 显式包只组合显式来源；显式子包也不能绕过直系约束。
                if dependency.flow
                    || (dependency.facade && !direct)
                    || (!dependency.explicit && (!dependency.facade || exports.is_some()))
                {
                    return None;
                }
                names.extend(
                    dependency
                        .names
                        .iter()
                        .filter(|n| !n.starts_with('_'))
                        .cloned(),
                );
            } else {
                let key = a.asname.as_ref().unwrap_or(&a.name).as_str();
                if matches!(key, "__all__" | "__path__" | "__getattr__") {
                    return None;
                }
                if !key.starts_with('_') {
                    names.insert(key.to_owned());
                }
            }
        }
    }
    if !imported {
        return None;
    }
    if let Some(exports) = exports {
        return exports
            .iter()
            .all(|n| names.contains(n) && allowed(n))
            .then_some(StarExports {
                instance: None,
                direct: Default::default(),
                facade: true,
                flow: false,
                hidden_flow: false,
                annotation_flow: false,
                own_eager_annotations: false,
                deletion_flow: false,
                deleted_public: Default::default(),
                unpublished_annotations: Default::default(),
                explicit: true,
                names: exports,
            });
    }
    for module in users {
        if let Some((parent, key)) = module.rsplit_once('.')
            && parent == package
            && !key.starts_with('_')
        {
            names.insert(key.to_owned());
        }
    }
    names
        .iter()
        .all(|n| allowed(n) || reducer(n))
        .then(|| StarExports {
            instance: None,
            direct: Default::default(),
            facade: true,
            flow: false,
            hidden_flow: false,
            annotation_flow: false,
            own_eager_annotations: false,
            deletion_flow: false,
            deleted_public: Default::default(),
            unpublished_annotations: Default::default(),
            explicit: false,
            names: names.into_iter().collect(),
        })
}

pub(crate) fn register(
    parsed: &ParsedModule,
    info: &crate::ModuleInfo,
    leaves: &Leaves,
    globals: &mut GlobalScope,
    vars: &mut Arena<ModuleVar>,
    slots: &mut FxHashMap<Name, ModuleVarId>,
) {
    if leaves.is_empty() {
        return;
    }
    if globals.instance_globals {
        instance::register(info, leaves, globals);
        return;
    }
    let mut fixed = BTreeSet::new();
    for stmt in crate::module_definitions::definitions(&parsed.module.body) {
        match stmt {
            ast::Stmt::FunctionDef(d) => {
                fixed.insert(d.name.as_str().to_owned());
            }
            ast::Stmt::ClassDef(d) => {
                fixed.insert(d.name.as_str().to_owned());
            }
            _ => {}
        }
    }
    let package = &info.package;
    let owner =
        info.name == *package && leaves.get(package).is_some_and(|p| p.facade && !p.explicit);
    let imports = crate::imports::collect_imports(&parsed.module.body, package);
    for (range, source) in edges(parsed, package) {
        let Some(plan) = leaves.get(&source) else {
            continue;
        };
        if plan.instance.is_some()
            || (plan.annotation_flow
                && leaves
                    .get(&info.name)
                    .is_some_and(|owner| !owner.annotation_flow))
        {
            continue;
        }
        // 新删除流只准直接普通接收方；不进入源中转、包或静态消费。
        if plan.deletion_flow
            && (!package.is_empty()
                || leaves.contains_key(&info.name)
                || flow_alias::has_static_use(parsed, &plan.names))
        {
            continue;
        }
        // 不可覆盖已经静态解析的函数、类、特例导入身份。其余写回与后续读取使用同一动态槽。
        // 同源同名绑定及隐式包内后续的单名自读都走动态槽。不开放其它导入身份。
        let self_read = owner
            && plan.facade
            && !plan.explicit
            && source.rsplit_once('.').is_some_and(|(p, _)| p == package);
        if plan.names.iter().any(|name| fixed.contains(name)) {
            continue;
        }
        let conflicts: BTreeSet<_> = plan
            .names
            .iter()
            .filter(|&name| {
                imports.iter().any(|r| {
                    &r.bind == name
                        && !(plan.facade
                            && (r.module == source
                                || (self_read
                                    && r.module == *package
                                    && self_read::single_after(parsed, package, range, name)))
                            && globals.dataclass_markers.is_empty()
                            && !globals
                                .exception_imports
                                .contains_key(&Name::from(name.as_str()))
                            && r.name.as_ref() == Some(name))
                })
            })
            .map(String::as_str)
            .collect();
        if !conflicts.is_empty() {
            if plan.deletion_flow {
                continue;
            }
            if plan.flow {
                if (!globals.ordinary_flow_alias_role
                    && !globals.package_flow_alias_sites.contains(&range))
                    || plan.explicit
                    || plan.facade
                {
                    continue;
                }
                let Some(aliases) = flow_alias::qualify(parsed, info, leaves, range, &conflicts)
                else {
                    continue;
                };
                // 不撤销任何已登记静态身份；实际消费在 HIR 完成后交叉核销。
                if aliases.iter().any(|(name, proof)| {
                    globals
                        .flow_alias_slots
                        .get(name)
                        .is_some_and(|previous| previous.import_range != proof.import_range)
                }) {
                    continue;
                }
                for (name, proof) in aliases {
                    if let Some(previous) = globals.flow_alias_slots.get_mut(&name) {
                        previous.star_ranges.extend(proof.star_ranges);
                    } else {
                        globals.flow_alias_slots.insert(name, proof);
                    }
                }
            } else {
                if !globals.dataclass_markers.is_empty()
                    || !overlap::accepted(parsed, info, range, leaves, &plan.direct, &conflicts)
                {
                    continue;
                }
                // 既有同源静态合同保持原行为；新普通流不使用此撤销机制。
                for name in conflicts {
                    globals.exception_imports.remove(&Name::from(name));
                }
            }
        }
        for n in &plan.names {
            let name = Name::from(n.as_str());
            let id = *slots.entry(name.clone()).or_insert_with(|| {
                vars.alloc(ModuleVar {
                    name,
                    range,
                    annotation: None,
                    is_global: true,
                    may_delete: false,
                    star_builtin_fallback: false,
                })
            });
            vars[id].is_global = true;
            vars[id].star_builtin_fallback |= plan.facade && reducer(n);
        }
        globals.star_imports.insert(range, plan.clone());
    }
}

/// 未解析的裸读也会预留原生公开槽，之后外部 setattr 会直接写槽而不进 DynamicAttributes。
/// 任意未列出的公开槽都阻止隐式方案，避免一次真写从星号导出中消失。
pub(crate) fn validate_slots(
    module: &crate::Module,
    leaves: &Leaves,
    errors: &mut Vec<ryupy_base::Diagnostic>,
) {
    if let Some(plan) = leaves.get(&module.info.name)
        && !plan.explicit
    {
        if plan.deletion_flow
            && plan.deleted_public.iter().any(|key| {
                !module
                    .vars
                    .iter()
                    .any(|(_, slot)| slot.name.as_str() == key && slot.may_delete)
            })
        {
            errors.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(module.file, module.functions[module.main].range),
                    "星号删除来源缺少真实可删除槽",
                )
                .with_code("E0100"),
            );
        }
        for (_, slot) in module.vars.iter() {
            let name = slot.name.as_str();
            if !name.starts_with('_')
                && !plan.names.iter().any(|n| n == name)
                && !(plan.annotation_flow && plan.unpublished_annotations.contains(name))
                && !(plan.deletion_flow && plan.deleted_public.contains(name) && slot.may_delete)
            {
                errors.push(
                    ryupy_base::Diagnostic::error(
                        ryupy_base::Span::new(module.file, slot.range),
                        format!("星号导入不能证明公开槽 `{name}` 的绑定状态"),
                    )
                    .with_code("E0100"),
                );
                break;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse(src: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("leaf.py", src);
        let (parsed, d) = ryupy_syntax::parse(file, src);
        assert!(d.is_empty(), "{d:?}");
        parsed
    }
    #[test]
    fn leaf_shapes_and_indirect_stores() {
        let plain = plan(&parse(
            "from .m import value as v\nname=1\n_p=2\nname=3\ndef f(): pass\n",
        ))
        .unwrap();
        assert!(!plain.explicit);
        assert_eq!(plain.names, ["v", "name", "f"]);
        let named = plan(&parse("__all__=['_a','b','b']\n")).unwrap();
        assert!(named.explicit);
        assert_eq!(named.names, ["_a", "b", "b"]);
        assert!(plan(&parse("__all__=()\n")).unwrap().names.is_empty());
        for src in [
            "if True: x=1",
            "from .x import *",
            "__all__=factory()",
            "def f():\n global x\n x=1",
            "print(x:=1)",
            "x:int",
            "len=1",
            "__all__=['__name__']",
            "__all__=[2]",
        ] {
            assert!(plan(&parse(src)).is_none(), "{src}");
        }
    }
    #[test]
    fn facade_only_composes_certified_direct_children_and_explicit_leaves() {
        let mut leaves = Leaves::new();
        leaves.insert(
            "p.leaf".into(),
            plan(&parse("__all__=['z','_private','z']")).unwrap(),
        );
        leaves.insert("p.plain".into(), plan(&parse("public = 1")).unwrap());
        let users = BTreeSet::from([
            "p.leaf".into(),
            "p.late".into(),
            "p._hidden".into(),
            "p.late.nested".into(),
        ]);
        let result = facade(
            &parse("from .leaf import *\nfrom .leaf import z as alias"),
            "p",
            &leaves,
            &users,
        )
        .unwrap();
        assert_eq!(result.names, ["alias", "late", "leaf", "z"]);
        leaves.insert("p".into(), result);
        assert!(facade(&parse("from p import *"), "p", &leaves, &users).is_none());
        assert!(facade(&parse("from p import *"), "p.inner", &leaves, &users).is_none());
        leaves.insert(
            "p.inner".into(),
            facade(&parse("from p.leaf import *"), "p.inner", &leaves, &users).unwrap(),
        );
        let mut users = users;
        users.insert("p.inner".into());
        let nested = facade(&parse("from .inner import *"), "p", &leaves, &users).unwrap();
        assert_eq!(nested.names, ["inner", "late", "leaf", "z"]);
        assert!(
            facade(
                &parse("from p.inner import *"),
                "p.sibling",
                &leaves,
                &users
            )
            .is_none()
        );
        for src in [
            "from .plain import *",
            "from .leaf import __all__",
            "from .leaf import z as len",
            "from .leaf import *\nx=1",
            "if True: from .leaf import *",
            "for i in (1, 2):\n from .leaf import *",
            "async def f(): return 1\nfrom .leaf import *",
            "from .leaf import *\nglobals()['added']=1",
        ] {
            assert!(facade(&parse(src), "p", &leaves, &users).is_none(), "{src}");
        }
    }

    #[test]
    fn explicit_package_filters_direct_imports_not_candidate_children() {
        let users = BTreeSet::from(["p.api".into(), "p.extra".into()]);
        let mut leaves = Leaves::new();
        leaves.insert("p.api".into(), plan(&parse("__all__=['z','x']")).unwrap());
        let imports = "from .api import *\nfrom .extra import y as a\n";
        let prove = |src: &str| facade(&parse(src), "p", &leaves, &users);
        let result = prove(&format!("{imports}__all__=['a','z','a']")).unwrap();
        assert!(result.facade && result.explicit);
        assert_eq!(result.names, ["a", "z", "a"]);
        for tail in [
            "__all__=['extra']",
            "__all__=['missing']",
            "__all__=['y']",
            "__all__=make()",
            "__all__=['z']\n__all__=['a']",
            "__all__=['x']\nfrom .api import x",
            "from .unknown import v\n__all__=['v']",
        ] {
            assert!(prove(&format!("{imports}{tail}")).is_none(), "{tail}");
        }
        leaves.insert("p".into(), result);
        assert!(facade(&parse("from p import *"), "q", &leaves, &users).is_none());
    }

    #[test]
    fn package_builtin_fallback_is_local_to_selected_slots() {
        let mut leaves = Leaves::new();
        let users = BTreeSet::from(["p.all".into(), "p.api".into()]);
        let pkg = parse("from .api import flag as any");
        let exports = facade(&pkg, "p", &leaves, &users).unwrap();
        leaves.insert("p".into(), exports);
        let lower = |src: &str| {
            crate::lower_module_with_stars(&parse(src), &Default::default(), src, &[], &leaves)
        };
        let (module, errors) = lower("saved=all\nfrom p import *\nprint(any, all)");
        assert!(errors.is_empty(), "{errors:?}");
        for name in ["any", "all", "api", "saved"] {
            let (_, slot) = module
                .vars
                .iter()
                .find(|(_, v)| v.name.as_str() == name)
                .unwrap();
            assert!(!slot.may_delete);
            assert_eq!(
                crate::uses_deleted_builtin_fallback(slot),
                matches!(name, "any" | "all")
            );
        }
        for src in [
            "__builtins__={}\nfrom p import *",
            "def all(): pass\nfrom p import *",
            "from builtins import any\nfrom p import *",
        ] {
            let (_, errors) = lower(src);
            assert!(errors.iter().any(|d| d.code == Some("E0100")), "{src}");
        }
        assert!(plan(&parse("__all__=['all']")).is_none());
    }

    #[test]
    fn star_only_at_direct_module_sites() {
        let p = parse("from .leaf import *\nif True:\n from other import *\n");
        assert_eq!(
            edges(&p, "pkg").map(|(_, m)| m).collect::<Vec<_>>(),
            ["pkg.leaf"]
        );
        let mut leaves = Leaves::new();
        leaves.insert("leaf".into(), plan(&parse("value=2")).unwrap());
        for src in [
            "def value(): pass\nfrom leaf import *",
            "import x as value\nfrom leaf import *",
            "if True:\n from leaf import *",
        ] {
            let (_, d) =
                crate::lower_module_with_stars(&parse(src), &Default::default(), src, &[], &leaves);
            assert!(d.iter().any(|e| e.message.contains("import *")), "{src}");
        }
        let src = "value=2\ndef f(): return outside";
        let info = crate::ModuleInfo {
            name: "leaf".into(),
            ..Default::default()
        };
        let (_, d) = crate::lower_module_with_stars(&parse(src), &info, src, &[], &leaves);
        assert!(d.iter().any(|e| e.message.contains("outside")));
    }
}
