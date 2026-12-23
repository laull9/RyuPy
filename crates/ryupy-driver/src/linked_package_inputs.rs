//! 按已有的资源锚和真实单成员语句筛选可中转的普通包；旧显式类模式不使用此选择器。
use super::super::Key;
use crate::{
    module_environments::ModuleEnvironmentPlan,
    modules::{self, SourceKind, SourceModule},
    resources::ResourcePlan,
};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_stmt},
};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::PathBuf,
};

pub(crate) struct Inputs<'a> {
    pub sources: &'a [SourceModule],
    pub environments: &'a [ModuleEnvironmentPlan<'a>],
    pub roots: &'a [PathBuf],
    pub resources: Option<&'a ResourcePlan>,
}
/// 只在已发现真实多基候选的普通 AOT 路径调用。不为类中转合成锚点。
pub(crate) fn eligible<'a>(cx: &Inputs<'a>) -> Vec<&'a SourceModule> {
    let Some(resources) = cx.resources else {
        return vec![];
    };
    let initial: Vec<_> = cx
        .sources
        .iter()
        .zip(cx.environments)
        .enumerate()
        .filter_map(|(index, (source, env))| {
            (source.kind == SourceKind::Package
                && !env.instance_globals()
                && source.hard
                && !source.candidate
                && source.catalog.is_none()
                && source.resource_discovery.is_none()
                && source.parse_diagnostics.is_empty()
                && source.package == source.name
                && source.file == "__init__.py"
                && resources
                    .module_location(index as u32)
                    .and_then(|s| s.strip_prefix(crate::resources::PREFIX))
                    == Some(source.logical_source.as_str()))
            .then_some(source)
        })
        .collect();
    if initial.is_empty() {
        return vec![];
    }
    // 多成员 IMPORT_NAME 必须先预取全表，现有 Legacy 逐项读取不能冒领。不进入已知有此歧义的包。
    struct Groups<'a> {
        own: &'a str,
        blocked: &'a mut BTreeSet<String>,
    }
    impl<'a> Visitor<'a> for Groups<'_> {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            if let ast::Stmt::ImportFrom(f) = stmt
                && (f.names.len() != 1 || f.names[0].name.as_str() == "*")
                && let Some(name) = ryupy_hir::imports::absolute_module(
                    f.module.as_ref().map(|n| n.as_str()),
                    f.level,
                    self.own,
                )
            {
                self.blocked.insert(name);
            }
            walk_stmt(self, stmt);
        }
    }
    let mut blocked = BTreeSet::new();
    let mut counts = BTreeMap::new();
    for s in cx.sources {
        let Ok(path) = s.resolved_source_path.canonicalize() else {
            return vec![];
        };
        *counts.entry(path).or_insert(0usize) += 1;
        let mut groups = Groups {
            own: &s.package,
            blocked: &mut blocked,
        };
        for st in &s.parsed.module.body {
            groups.visit_stmt(st)
        }
    }
    let unique =
        |src: &SourceModule| crate::default_package_globals::unique_source(src, cx.roots, &counts);
    initial
        .into_iter()
        .filter(|s| {
            !blocked.contains(&s.name)
                && unique(s)
                && modules::package_prefixes(&s.name).iter().all(|parent| {
                    cx.sources.iter().any(|a| {
                        a.name == *parent
                            && a.package == a.name
                            && a.kind == SourceKind::Package
                            && a.hard
                            && !a.candidate
                            && a.catalog.is_none()
                            && unique(a)
                    })
                })
        })
        .collect()
}

/// 同一模块内的真正类名无需导入；若源码显式从自己导入，仍须有真实绝对来源。
pub(crate) fn imports_key(source: &SourceModule, key: &Key) -> bool {
    source.parsed.module.body.iter().any(|st| matches!(st, ast::Stmt::ImportFrom(f)
        if ryupy_hir::imports::absolute_module(f.module.as_ref().map(|m|m.as_str()),f.level,&source.package).as_ref() == Some(&key.0)
            && f.names.iter().any(|a|a.name.as_str()==key.1)))
}
/// 必须唯一命中准确绑定，不能把相同名字的另一位置（含多别名、私名、嵌套作用域）当成证据。
pub(crate) fn site(
    source: &SourceModule,
    key: &Key,
) -> Option<(TextRange, (String, String, String))> {
    let mut at = None;
    for st in &source.parsed.module.body {
        let ast::Stmt::ImportFrom(f) = st else {
            continue;
        };
        let Some(module) = ryupy_hir::imports::absolute_module(
            f.module.as_ref().map(|m| m.as_str()),
            f.level,
            &source.package,
        ) else {
            continue;
        };
        if module != key.0 || !f.names.iter().any(|a| a.name.as_str() == key.1) {
            continue;
        }
        let [alias] = f.names.as_slice() else {
            return None;
        };
        if f.level != 0 || at.is_some() || alias.name.starts_with("__") {
            return None;
        }
        let local = alias.asname.as_ref().unwrap_or(&alias.name).to_string();
        at = Some((st.range(), (key.0.clone(), key.1.clone(), local)));
    }
    at
}
