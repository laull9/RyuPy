//! 只迁移已认证的文件执行：文件必须把具体函数/自身发布到本图的另一普通模块后仍可能失败。
use crate::{
    Session, default_package_globals, module_environments,
    modules::{self, SourceKind, SourceModule},
};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

fn genuine(source: &SourceModule, roots: &[PathBuf]) -> bool {
    if source.kind != SourceKind::ModuleFile
        || source.name.contains('.')
        || !source.hard
        || source.candidate
        || source.catalog.is_some()
        || source.resource_discovery.is_some()
        || !source.parse_diagnostics.is_empty()
    {
        return false;
    }
    let leaf = format!("{}.py", source.name);
    let Some((path, SourceKind::ModuleFile)) = modules::resolve_in(roots, &source.name) else {
        return false;
    };
    let Ok(path) = std::path::absolute(path) else {
        return false;
    };
    let Ok(real) = path.canonicalize() else {
        return false;
    };
    if path != real
        || source.resolved_source_path != real
        || !real.ends_with(Path::new(&leaf))
        || source.logical_source != format!("modules/{leaf}")
    {
        return false;
    }
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::fs::MetadataExt;
        std::fs::symlink_metadata(real).is_ok_and(|m| m.is_file() && m.nlink() == 1)
    }
    #[cfg(not(target_os = "linux"))]
    false
}
pub(super) fn select(
    session: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
) -> BTreeSet<usize> {
    if !cfg!(target_os = "linux") || !module_environments::default_direct_allowed(session) {
        return BTreeSet::new();
    }
    let mut chosen = BTreeSet::new();
    let mut stars = None;
    for (index, src) in sources.iter().enumerate() {
        if src.kind != SourceKind::ModuleFile
            || !src.hard
            || src.candidate
            || src.catalog.is_some()
            || src.name.contains('.')
            || !src.parse_diagnostics.is_empty()
        {
            continue;
        }
        let sinks = ryupy_hir::published_before_raise(&src.parsed, &src.name);
        if !sinks.is_empty()
            && genuine(src, roots)
            && !stars
                .get_or_insert_with(|| default_package_globals::protected(sources))
                .contains(&src.name)
            && sinks
                .iter()
                .any(|n| sources.iter().any(|s| s.name == *n && genuine(s, roots)))
        {
            chosen.insert(index);
        }
    }
    chosen
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    #[test]
    fn selection_proves_both_files_and_does_not_steal_star_or_explicit_policy() {
        let root = crate::test_temp::Root::new("failed-init-ownership");
        let root = root.as_path();
        let write = |n: &str, v: &str| std::fs::write(root.join(n), v).unwrap();
        let selected = |mut session: Session| {
            let (sources, _) =
                modules::load_program(&mut session, &root.join("entry.py"), &[]).unwrap();
            select(&session, &sources, &[root.to_path_buf()])
                .iter()
                .map(|i| sources[*i].name.clone())
                .collect::<Vec<_>>()
        };
        write("entry.py", "import origin\n");
        write(
            "origin.py",
            "import sink\ndef callback(): return 1\nsink.item=callback\nraise ValueError()\n",
        );
        write("sink.py", "item=None\n");
        assert_eq!(selected(Session::default()), ["origin"]);
        assert!(
            selected(Session {
                module_environment_policy:
                    module_environments::ModuleEnvironmentPolicy::ExplicitOnly,
                ..Default::default()
            })
            .is_empty()
        );
        write("consumer.py", "from origin import *\n");
        write("entry.py", "import consumer\nimport origin\n");
        assert!(selected(Session::default()).is_empty());
        write("entry.py", "import origin\n");
        std::fs::rename(root.join("sink.py"), root.join("actual.py")).unwrap();
        std::os::unix::fs::symlink(root.join("actual.py"), root.join("sink.py")).unwrap();
        assert!(selected(Session::default()).is_empty());
    }
}
