//! 通过真实普通源图把消费端的命名空间需求交给既有 InstanceGlobals ABI；不拦截 getattr。
use super::{
    Session, default_package_globals, escaping_initialization, module_environments,
    modules::SourceModule,
};
use ryupy_hir::NamespaceDemand;
use std::{collections::BTreeMap, path::PathBuf};

/// 来自实际反射需求分析的普通已认证源；单一运行计划内，不能借成员名、索引或另一解析冒用。
#[derive(Clone, Copy)]
pub(crate) struct SelectedFile<'a> {
    index: usize,
    source: &'a SourceModule,
}
impl SelectedFile<'_> {
    pub(crate) fn matches(self, index: usize, source: &SourceModule) -> bool {
        self.index == index && std::ptr::eq(self.source, source)
    }
}

pub(super) fn select<'a>(
    session: &Session,
    sources: &'a [SourceModule],
    roots: &[PathBuf],
) -> BTreeMap<usize, SelectedFile<'a>> {
    if !cfg!(target_os = "linux")
        || session.module_environment_policy
            != module_environments::ModuleEnvironmentPolicy::CatalogOnly
        || !module_environments::default_direct_allowed(session)
    {
        return Default::default();
    }
    let protected = default_package_globals::protected(sources);
    let mut selected = BTreeMap::new();
    for source in sources {
        if !source.hard
            || source.candidate
            || source.catalog.is_some()
            || !source.parse_diagnostics.is_empty()
            || !(source.text.contains("__dict__") || source.text.contains("__globals__"))
        {
            continue;
        }
        for demand in ryupy_hir::namespace_demands(&source.parsed) {
            let (name, member) = match &demand {
                NamespaceDemand::OwnFunction => (source.name.as_str(), None),
                NamespaceDemand::ImportedModule(name) => (name.as_str(), None),
                NamespaceDemand::ImportedFunction { module, name } => {
                    (module.as_str(), Some(name.as_str()))
                }
            };
            let Some((i, target)) = sources.iter().enumerate().find(|(_, s)| s.name == name) else {
                continue;
            };
            if protected.contains(name)
                || !escaping_initialization::genuine(target, roots)
                || member.is_some_and(|member| {
                    !ryupy_hir::has_direct_reflectable_definition(&target.parsed, member)
                })
                || !ryupy_hir::validate_instance_aot_direct_globals(&target.parsed, false)
                    .is_empty()
            {
                continue;
            }
            selected.insert(
                i,
                SelectedFile {
                    index: i,
                    source: target,
                },
            );
        }
    }
    selected
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    #[test]
    fn only_real_ordinary_source_definitions_may_receive_reflection_demand() {
        let root = crate::test_temp::Root::new("reflection-source-owner");
        let write = |name: &str, text: &str| std::fs::write(root.join(name), text).unwrap();
        write(
            "entry.py",
            "from origin import read as a\nimport alias\nimport pkg\nprint(a.__globals__,alias.read.__globals__,pkg.__dict__)\n",
        );
        write("origin.py", "value=1\ndef read(): return value\n");
        write("alias.py", "from origin import read\n");
        std::fs::create_dir(root.join("pkg")).unwrap();
        write("pkg/__init__.py", "def read(): return 0\n");
        let choose = |mut sess: Session| {
            let (sources, _) =
                super::super::modules::load_program(&mut sess, &root.join("entry.py"), &[])
                    .unwrap();
            select(&sess, &sources, std::slice::from_ref(&*root))
                .keys()
                .map(|i| sources[*i].name.clone())
                .collect::<Vec<_>>()
        };
        assert_eq!(choose(Session::default()), ["origin"]);
        write(
            "entry.py",
            "from alias import read\nprint(read.__globals__)\n",
        );
        assert!(choose(Session::default()).is_empty());
        write(
            "entry.py",
            "import origin as m\nprint(m.__dict__)\nfrom origin import *\n",
        );
        assert!(choose(Session::default()).is_empty());
        write("entry.py", "import origin as m\nprint(m.__dict__)\n");
        std::fs::rename(root.join("origin.py"), root.join("actual.py")).unwrap();
        std::os::unix::fs::symlink(root.join("actual.py"), root.join("origin.py")).unwrap();
        assert!(choose(Session::default()).is_empty());
    }
}
