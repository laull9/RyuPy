//! 只为已核准类体的直接 from 读取寻找真实硬源码中的普通顶层 def。不是模块名/函数名白名单。
use super::Plans;
use crate::{
    module_environments::ModuleEnvironmentPlan,
    modules::{SourceKind, SourceModule},
};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Default)]
pub(crate) struct FunctionSites {
    declarations: BTreeMap<String, TextRange>,
    reads: Vec<(TextRange, (String, String))>,
}
impl FunctionSites {
    /// 实例路径只可作为签发方，不能用提供方凭据认证该模块内的类体。
    pub(crate) fn provider_only(&self) -> bool {
        !self.declarations.is_empty() && self.reads.is_empty()
    }
}
pub(crate) fn plan(
    sources: &[SourceModule],
    envs: &[ModuleEnvironmentPlan],
    classes: &Plans,
    proved_instance: impl Fn(usize) -> bool,
) -> BTreeMap<String, FunctionSites> {
    let mut result = BTreeMap::<String, FunctionSites>::new();
    if !classes
        .values()
        .any(|g| g.values().any(|s| s.starts_with("@linked:@live:")))
    {
        return result;
    }
    let providers: BTreeMap<_, _> = sources
        .iter()
        .zip(envs)
        .enumerate()
        .filter(|(index, (s, e))| {
            s.hard
                && !s.candidate
                && s.catalog.is_none()
                && s.parse_diagnostics.is_empty()
                && s.kind == SourceKind::ModuleFile
                && (!e.instance_globals() || e.automatic && proved_instance(*index))
        })
        .map(|(_, (s, _))| (s.name.as_str(), s))
        .collect();
    let mut targets = BTreeMap::<(String, String), Option<TextRange>>::new();
    for (&module, source) in &providers {
        let Some(family) = classes.get(module) else {
            continue;
        };
        let mut prior = BTreeMap::<String, (String, String)>::new();
        for stmt in &source.parsed.module.body {
            if matches!(stmt, ast::Stmt::ImportFrom(_)) {
                for req in
                    ryupy_hir::imports::collect_imports(std::slice::from_ref(stmt), &source.package)
                {
                    if let Some(name) = req.name {
                        prior.insert(req.bind, (req.module, name));
                    }
                }
            }
            let ast::Stmt::ClassDef(class) = stmt else {
                continue;
            };
            if !family
                .get(class.name.as_str())
                .is_some_and(|p| p.starts_with("@linked:@live:"))
            {
                continue;
            }
            let mut local = BTreeSet::new();
            for item in &class.body {
                if let ast::Stmt::FunctionDef(f) = item {
                    local.insert(f.name.as_str());
                }
                let ast::Stmt::Assign(a) = item else {
                    continue;
                };
                let [ast::Expr::Name(lhs)] = a.targets.as_slice() else {
                    continue;
                };
                let rhs = match a.value.as_ref() {
                    ast::Expr::Name(n) if !local.contains(n.id.as_str()) => {
                        prior.get(n.id.as_str())
                    }
                    _ => None,
                };
                local.insert(lhs.id.as_str());
                let Some((m, n)) = rhs else {
                    continue;
                };
                let Some((&owner, provider)) = providers.get_key_value(m.as_str()) else {
                    continue;
                };
                // 仅真实的唯一词法定义；同拼写原生注册、嵌套 def、重定义和装饰返回值均无此签发位置。
                let key = (owner.to_owned(), n.clone());
                let declared = *targets.entry(key).or_insert_with(|| {
                    let mut defs = provider.parsed.module.body.iter().filter_map(|s| match s {
                        ast::Stmt::FunctionDef(f) if f.name.as_str() == n => Some(f),
                        _ => None,
                    });
                    let f = defs.next()?;
                    (defs.next().is_none()
                        && !f.is_async
                        && f.decorator_list.is_empty()
                        && f.type_params.is_none()
                        && !n.starts_with("__"))
                    .then(|| f.range())
                });
                if let Some(point) = declared {
                    result
                        .entry(m.clone())
                        .or_default()
                        .declarations
                        .insert(n.clone(), point);
                    result
                        .entry(module.to_owned())
                        .or_default()
                        .reads
                        .push((a.range(), (m.clone(), n.clone())));
                }
            }
        }
    }
    result
}
pub(crate) fn mark(hir: &mut ryupy_hir::Module, sites: &FunctionSites) -> anyhow::Result<()> {
    for (name, &range) in &sites.declarations {
        // 两种模块 ABI 的公开定义写入不同。只能认证模块根的直接、唯一、无装饰词法定义。
        let body = &hir.functions[hir.main].body;
        let mut ids = body.root.iter().filter_map(|&st| {
            let f = match &body.stmts[st].kind {
                ryupy_hir::StmtKind::FunctionDefaults(f) if !hir.info.instance_globals => *f,
                ryupy_hir::StmtKind::DecoratedDef {
                    func,
                    target: ryupy_hir::AssignTarget::ModuleVar(v),
                    decorators,
                } if decorators.is_empty()
                    && hir.info.instance_globals
                    && hir.vars[*v].name.as_str() == name =>
                {
                    *func
                }
                _ => return None,
            };
            let d = &hir.functions[f];
            (d.range == range
                && d.name.as_str() == name
                && d.definition
                    .as_ref()
                    .is_some_and(|s| s.lexical_qualname == *name))
            .then_some(f)
        });
        let id = ids
            .next()
            .ok_or_else(|| anyhow::anyhow!("缺少模块内实际顶层函数定义点"))?;
        anyhow::ensure!(ids.next().is_none(), "模块内实际顶层函数定义点重复");
        hir.linked_class_sites.issued.insert(id);
    }
    for (range, (module, name)) in &sites.reads {
        anyhow::ensure!(
            hir.linked_class_sites.values.contains_key(range),
            "function receipt has no actual class value capture"
        );
        anyhow::ensure!(
            hir.linked_class_sites
                .function_reads
                .insert(*range, (module.clone(), name.clone()))
                .is_none(),
            "repeated linked function source range"
        );
    }
    Ok(())
}
