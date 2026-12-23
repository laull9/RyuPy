//! 为真实硬依赖包授予模块字典：从本次图、搜索根、原文件与包身份共同证明，不按包名分配能力。
use crate::{
    Session, module_environments,
    modules::{self, SourceKind, SourceModule},
};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

/// 一次完整扫描保留原始文件名，供缺失证明或“只有一个真实文件候选”复用；无法读取则无证据。
pub(crate) fn child_directory(dir: &Path) -> Option<BTreeSet<String>> {
    std::fs::read_dir(dir)
        .ok()?
        .map(|e| Some(e.ok()?.file_name().to_str()?.to_owned()))
        .collect()
}
/// 只绑定本次不可变 sources 的索引；其他模块可消费认证结果，但不能伪造非空证明。
#[derive(Default)]
pub(crate) struct VerifiedPackages(BTreeSet<usize>);
impl VerifiedPackages {
    pub(crate) fn fromlist_with_star(
        &self,
        sources: &[SourceModule],
        pair: Option<&crate::package_star_pair::Pair>,
    ) -> ryupy_hir::NativeFromListTargets {
        if self.0.is_empty() && pair.is_none() {
            return None;
        }
        Some(std::sync::Arc::new(
            self.indices()
                .chain(pair.map(|p| p.owner))
                .map(|i| {
                    let src = &sources[i];
                    // 什么类型的同根文件/目录都保留为“可能存在”：包括扩展模块、pyc 和未认证的命名空间。
                    // 目录不可完整读取、有非UTF8项时不签发任何负向证据。
                    let occupied = src.resolved_source_path.parent().and_then(|dir| {
                        Some(
                            child_directory(dir)?
                                .into_iter()
                                .map(|n| n.split('.').next().expect("nonempty split").to_owned())
                                .collect(),
                        )
                    });
                    (
                        src.name.clone(),
                        ryupy_hir::NativePackageChildren { occupied },
                    )
                })
                .collect(),
        ))
    }
    pub(crate) fn contains(&self, index: &usize) -> bool {
        self.0.contains(index)
    }
    pub(crate) fn indices(&self) -> impl Iterator<Item = usize> + '_ {
        self.0.iter().copied()
    }
}

/// 实际星号来源与接收者必须保持 Legacy；纯祖先可由同图身份单独证明。
fn protected(sources: &[SourceModule]) -> BTreeSet<String> {
    let mut protected = BTreeSet::new();
    for src in sources {
        for (_, target) in ryupy_hir::legacy_star::edges(&src.parsed, &src.package) {
            for name in [&src.name, &target] {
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
) -> VerifiedPackages {
    if !cfg!(target_os = "linux") || !module_environments::default_direct_allowed(sess) {
        return VerifiedPackages::default();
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
        return VerifiedPackages::default();
    }
    let stars = protected(sources);
    let mut owners = BTreeMap::new();
    for src in sources {
        let Ok(path) = src.resolved_source_path.canonicalize() else {
            return VerifiedPackages::default();
        };
        *owners.entry(path).or_insert(0usize) += 1;
    }
    VerifiedPackages(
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
            .collect(),
    )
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
            .indices()
            .map(|i| sources[i].name.clone())
            .collect()
    }
    const PACKAGE: &str = "def keys():\n    return [k for k in globals()]\n";
    #[test]
    fn genuine_ancestors_keep_owned_namespace_but_star_module_endpoints_stay_legacy() {
        let root = crate::test_temp::Root::new("package-star-ancestors");
        for package in ["p", "q", "free"] {
            write(&root, &format!("{package}/__init__.py"), PACKAGE);
        }
        for leaf in ["p/leaf.py", "q/leaf.py"] {
            write(&root, leaf, "value = 17\n");
        }
        write(&root, "p/consumer.py", "from q.leaf import *\n");
        let names = |source: &str| chosen(&root, source).into_iter().collect::<BTreeSet<_>>();
        assert_eq!(
            names("from p.leaf import *\nimport free\n"),
            BTreeSet::from(["p".into(), "free".into()])
        );
        assert_eq!(
            names("import p.consumer\n"),
            BTreeSet::from(["p".into(), "q".into()])
        );
        assert!(names("from p import *\n").is_empty());
        write(
            &root,
            "p/__init__.py",
            &format!("{PACKAGE}from q.leaf import *\n"),
        );
        assert_eq!(names("import p\n"), BTreeSet::from(["q".into()]));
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
