//! 为真实硬依赖包授予模块字典：从本次图、搜索根、原文件与包身份共同证明，不按包名分配能力。
use crate::{
    Session, module_environments,
    modules::{self, SourceKind, SourceModule},
};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

/// 现有 Legacy 星号导入依赖两端及其父包保持 Legacy。包不能只检查自己的正文。
fn protected(sources: &[SourceModule]) -> BTreeSet<String> {
    let mut protected = BTreeSet::new();
    for src in sources {
        for (_, target) in ryupy_hir::legacy_star::edges(&src.parsed, &src.package) {
            for name in [&src.name, &target] {
                protected.extend(modules::package_prefixes(name));
                protected.insert(name.to_string());
            }
        }
    }
    protected
}

pub(super) fn select(
    sess: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
) -> BTreeSet<usize> {
    if !cfg!(target_os = "linux") || !module_environments::default_direct_allowed(sess) {
        return BTreeSet::new();
    }
    let candidates: Vec<_> = sources
        .iter()
        .enumerate()
        .filter(|(_, s)| {
            s.kind == SourceKind::Package
                && s.name == s.package
                && s.file == "__init__.py"
                && s.hard
                && !s.candidate
                && s.catalog.is_none()
                && s.resource_discovery.is_none()
                && s.parse_diagnostics.is_empty()
                && ryupy_hir::package_direct_globals_required(&s.parsed)
        })
        .collect();
    if candidates.is_empty() {
        return BTreeSet::new();
    }
    let stars = protected(sources);
    let mut owners = BTreeMap::new();
    for src in sources {
        let Ok(path) = src.resolved_source_path.canonicalize() else {
            return BTreeSet::new();
        };
        *owners.entry(path).or_insert(0usize) += 1;
    }
    candidates
        .into_iter()
        .filter_map(|(index, s)| {
            if stars.contains(&s.name) || !unique_source(s, roots, &owners) {
                return None;
            }
            // 嵌套包父链同样必须是真实 Package；不能从第二个搜索根拼凑。
            for name in modules::package_prefixes(&s.name) {
                let ancestor = sources.iter().find(|p| p.name == name)?;
                if ancestor.kind != SourceKind::Package
                    || !ancestor.hard
                    || ancestor.candidate
                    || ancestor.catalog.is_some()
                    || ancestor.package != name
                    || !unique_source(ancestor, roots, &owners)
                {
                    return None;
                }
            }
            Some(index)
        })
        .collect()
}

fn unique_source(src: &SourceModule, roots: &[PathBuf], owners: &BTreeMap<PathBuf, usize>) -> bool {
    let Some((path, SourceKind::Package)) = modules::resolve_in(roots, &src.name) else {
        return false;
    };
    let Ok(path) = std::path::absolute(path) else {
        return false;
    };
    let Ok(canonical) = path.canonicalize() else {
        return false;
    };
    let tail = format!("{}/__init__.py", src.name.replace('.', "/"));
    if path != canonical
        || canonical != src.resolved_source_path
        || !canonical.ends_with(Path::new(&tail))
        || owners.get(&canonical) != Some(&1)
        || src.logical_source != format!("modules/{tail}")
    {
        return false;
    }
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::fs::MetadataExt;
        std::fs::symlink_metadata(canonical).is_ok_and(|m| m.is_file() && m.nlink() == 1)
    }
    #[cfg(not(target_os = "linux"))]
    false
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    fn write(root: &Path, name: &str, source: &str) {
        let path = root.join(name);
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path, source).unwrap();
    }
    fn chosen(root: &Path, entry: &str) -> Vec<String> {
        write(root, "entry.py", entry);
        let mut session = Session::default();
        let (sources, _) =
            modules::load_program(&mut session, &root.join("entry.py"), &[]).unwrap();
        select(&session, &sources, &[root.to_owned()])
            .into_iter()
            .map(|i| sources[i].name.clone())
            .collect()
    }
    const PACKAGE: &str = "def keys():\n    return [k for k in globals()]\n";
    #[test]
    fn source_and_receiver_ancestors_of_star_stay_legacy() {
        let root = crate::test_temp::Root::new("package-star-ancestors");
        for package in ["p", "q", "free"] {
            write(&root, &format!("{package}/__init__.py"), PACKAGE);
        }
        for leaf in ["p/leaf.py", "q/leaf.py"] {
            write(&root, leaf, "value = 17\n");
        }
        write(&root, "p/consumer.py", "from q.leaf import *\n");
        assert_eq!(
            chosen(&root, "from p.leaf import *\nimport free\n"),
            ["free"]
        );
        assert_eq!(chosen(&root, "import p.consumer\nimport free\n"), ["free"]);
    }
    #[test]
    fn package_path_is_unique_and_requires_a_real_parent_chain() {
        let root = crate::test_temp::Root::new("package-source-identity");
        write(&root, "p/__init__.py", "");
        write(&root, "p/child/__init__.py", PACKAGE);
        assert_eq!(chosen(&root, "import p.child\n"), ["p.child"]);
        assert!(chosen(&root, "import p.child.__init__\n").is_empty());
        std::fs::hard_link(root.join("p/child/__init__.py"), root.join("copy.py")).unwrap();
        assert!(chosen(&root, "import p.child\n").is_empty());
    }
}
