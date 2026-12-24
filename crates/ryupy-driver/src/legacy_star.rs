//! 只给默认原生 Legacy 实际选入的用户源码叶子授予星号导入；不能凭 catalog 名单猜测闭包。
mod composed;
pub(crate) mod instance;
#[cfg(target_os = "linux")]
pub(crate) mod qualified;
use crate::{
    ModuleEnvironmentPolicy, Session,
    module_environments::ModuleEnvironmentPlan,
    modules::{SourceKind, SourceModule},
};
use ryupy_hir::legacy_star::{Leaves, edges, facade};
use std::collections::BTreeSet;

fn enabled(sess: &Session) -> bool {
    sess.cpython_provider.is_none()
        && sess.cpython_provider_state.plan.is_none()
        && !sess.experimental_stock_module_namespaces
        && !sess.experimental_stock_thin_functions
        && !sess.fixed_binding_build
        && sess.instance_modules.is_empty()
        && sess.module_environment_policy != ModuleEnvironmentPolicy::OrdinaryDynamicPilot
}

pub(crate) fn enqueue(sess: &Session, module: &SourceModule, queue: &mut Vec<String>) {
    if enabled(sess) {
        queue.extend(edges(&module.parsed, &module.package).map(|(_, name)| name));
    } else if sess.experimental_package_globals
        && let Some(plan) = &sess.experimental_instance_star_plan
        && sess.instance_modules.contains(&module.name)
    {
        for (_, name) in edges(&module.parsed, &module.package) {
            if plan.iter().any(|s| instance::source_name(s) == name)
                && name.rsplit_once('.').is_some_and(|(p, _)| p == module.name)
            {
                queue.push(name);
            }
        }
    } else if sess.experimental_package_globals
        && let Some(source) = &sess.experimental_instance_star_source
        && source
            .rsplit_once('.')
            .is_some_and(|(p, _)| p == module.name)
        && sess.instance_modules.contains(&module.name)
        && edges(&module.parsed, &module.package).any(|(_, name)| &name == source)
    {
        queue.push(source.clone());
    }
}

#[derive(Default)]
pub(crate) struct Plans {
    instance_edge: bool,
    publication: Option<instance::Publication>,
    users: BTreeSet<String>,
    leaves: Leaves,
    denied: Leaves,
}

impl Plans {
    pub(crate) fn link_publication(
        &self,
        program: &mut ryupy_mir::LinkedProgram,
    ) -> anyhow::Result<()> {
        if let Some(proof) = &self.publication {
            program.ordered_parent_read = Some(Box::new(proof.resolve(program)?));
        }
        Ok(())
    }

    pub(crate) fn package_key_guards(&self, module: &SourceModule) -> bool {
        module.kind == SourceKind::Package
            && self.users.contains(&module.name)
            && !self.instance_edge
    }

    pub(crate) fn for_module(&self, name: &str) -> &Leaves {
        if self.users.contains(name) {
            &self.leaves
        } else {
            &self.denied
        }
    }
}

pub(crate) fn plans(
    sess: &Session,
    sources: &[SourceModule],
    plans: &[ModuleEnvironmentPlan],
    certified_packages: &crate::default_package_globals::VerifiedPackages,
) -> Plans {
    plans_with_qualified(sess, sources, plans, certified_packages, &|_| false)
}

pub(crate) fn plans_with_qualified(
    sess: &Session,
    sources: &[SourceModule],
    plans: &[ModuleEnvironmentPlan],
    certified_packages: &crate::default_package_globals::VerifiedPackages,
    qualified: &dyn Fn(&SourceModule) -> bool,
) -> Plans {
    if !enabled(sess) {
        return Plans::default();
    }
    // 不能只认证叶子：所有祖先都必须是同图硬选入的普通 Legacy 用户包。
    let ordinary = |s: &SourceModule, p: &ModuleEnvironmentPlan| {
        !p.instance_globals() && !s.candidate && s.catalog.is_none() && s.hard
    };
    let packages: BTreeSet<_> = sources
        .iter()
        .zip(plans)
        .filter(|(s, p)| ordinary(s, p) && s.kind == SourceKind::Package)
        .map(|(s, _)| s.name.as_str())
        .collect();
    // 只用于判定叶子/接收方的包血统。认证过的原生祖先从不进入 users / leaves / facade。
    // 上游集合绑定同一次闭图索引、规范文件及真实 package，已排除所有星号导入的实际端点。
    let mut lineage = packages.clone();
    for i in certified_packages.indices() {
        let s = &sources[i];
        let p = &plans[i];
        if s.kind == SourceKind::Package
            && p.instance_globals()
            && p.automatic
            && p.capabilities.package_globals
            && p.capabilities.direct_globals
            && !p.capabilities.provider_namespace
            && !p.capabilities.entry_namespace
        {
            lineage.insert(&s.name);
        }
    }
    let users: BTreeSet<_> = sources
        .iter()
        .zip(plans)
        .filter(|(s, p)| {
            ordinary(s, p)
                && crate::modules::package_prefixes(&s.name)
                    .iter()
                    .all(|name| lineage.contains(name.as_str()))
        })
        .map(|(s, _)| s.name.clone())
        .collect();
    let wanted: BTreeSet<_> = sources
        .iter()
        .filter(|s| users.contains(&s.name))
        .flat_map(|s| edges(&s.parsed, &s.package).map(|(_, name)| name))
        .collect();
    let mut leaves = composed::leaves(
        sess,
        sources.iter().filter(|s| {
            wanted.contains(&s.name) && users.contains(&s.name) && s.kind == SourceKind::ModuleFile
        }),
        qualified,
    );
    // 包之间仅准入指向直系子包的星号边。子包名以父包名为真前缀，因此逆字典序就是
    // 自底向上的证明顺序；既不递归重扫，也不改变语句或模块的实际执行顺序。
    let mut facades: Vec<_> = sources
        .iter()
        .filter(|s| {
            packages.contains(s.name.as_str())
                && users.contains(&s.name)
                && wanted.contains(&s.name)
        })
        .collect();
    facades.sort_unstable_by(|a, b| b.name.cmp(&a.name));
    for s in facades {
        if let Some(plan) = facade(&s.parsed, &s.name, &leaves, &users) {
            leaves.insert(s.name.clone(), plan);
        }
    }
    Plans {
        users,
        instance_edge: false,
        publication: None,
        leaves,
        denied: Leaves::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ordinary_package_chain_required_for_both_ends() {
        let root = crate::test_temp::Root::new("legacy-star");
        std::fs::create_dir(root.join("p")).unwrap();
        for (path, text) in [
            ("main.py", "from p.leaf import *"),
            ("p/__init__.py", ""),
            ("p/leaf.py", "value=1"),
        ] {
            std::fs::write(root.join(path), text).unwrap();
        }
        let mut sess = Session {
            module_environment_policy: ModuleEnvironmentPolicy::CatalogOnly,
            ..Default::default()
        };
        let (sources, _) =
            crate::modules::load_program(&mut sess, &root.join("main.py"), &[]).unwrap();
        let selected: Vec<_> = sources
            .iter()
            .map(|s| crate::module_environments::plan(&sess, s, false))
            .collect();
        assert!(
            plans(&sess, &sources, &selected, &Default::default())
                .for_module("__main__")
                .contains_key("p.leaf")
        );
        for name in ["__main__", "p", "p.leaf"] {
            let mut replaced = selected.clone();
            let index = sources.iter().position(|s| s.name == name).unwrap();
            replaced[index].execution = ryupy_mir::ModuleExecutionKind::InstanceGlobals;
            replaced[index].capabilities.provider_namespace = true;
            assert!(
                plans(&sess, &sources, &replaced, &Default::default())
                    .for_module("__main__")
                    .is_empty()
            );
        }
        sess.experimental_stock_module_namespaces = true;
        assert!(
            plans(&sess, &sources, &selected, &Default::default())
                .for_module("__main__")
                .is_empty()
        );
    }
}
