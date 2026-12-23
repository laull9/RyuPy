//! 为单一真实搜索根的完整硬源图试验已有默认 Kind2 位置协议。不能认证时保留原计划。
use crate::modules::{SourceKind, SourceModule};
use crate::{ModuleEnvironmentPolicy, Session, resources};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

// 与可选来源域分开：绝不附带候选/目录发现、显式资源权限，也不为静态分析新增导入。
pub(super) fn plan(
    sess: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
    input: usize,
) -> Option<resources::ResourcePlan> {
    if !sess.default_source_state.aot_request {
        return None;
    }
    let selected = candidates(sess, sources, roots, input)?;
    let mut plan = resources::ResourcePlan::automatic(sources).ok()?;
    plan.locations
        .retain(|l| selected.contains(&(l.module_id as usize)));
    plan.selected = selected;
    Some(plan)
}
pub(super) fn candidates(
    sess: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
    input: usize,
) -> Option<BTreeSet<usize>> {
    if !crate::default_aot::eligible(sess, true, false)
        || sess.module_environment_policy != ModuleEnvironmentPolicy::CatalogOnly
        || sess.cpython_provider_state.plan.is_some()
        || sess.native_aot_package
        || sess.bundle_data.is_some()
        || sess.native_locales.is_some()
        || sess.cpython_native_components.is_some()
        || sess.experimental_package_globals
        || sess.experimental_instance_star_source.is_some()
        || sess.experimental_instance_star_plan.is_some()
        || sess.fixed_binding_build
        || sess.experimental_stock_module_namespaces
        || sess.experimental_stock_thin_functions
        || roots.len() != 1
        || sources.len() > resources::DEFAULT_LOCATION_LIMIT
        || sess
            .default_source_state
            .plan
            .runtime_payload()
            .ok()?
            .is_some()
        || sources.iter().any(|s| {
            !s.hard || s.candidate || s.catalog.is_some() || !s.parse_diagnostics.is_empty()
        })
    {
        return None;
    }
    let entry = sources.get(input)?;
    if entry.kind != SourceKind::Entry {
        return None;
    }
    let root = entry.resolved_source_path.parent()?;
    let input_root = if roots[0].is_absolute() {
        roots[0].clone()
    } else {
        std::env::current_dir().ok()?.join(&roots[0])
    };
    if root != input_root {
        return None;
    }
    let mut dirs = DirectoryIndex::default();
    let by_name: BTreeMap<_, _> = sources
        .iter()
        .enumerate()
        .map(|(i, s)| (s.name.as_str(), (i, s)))
        .collect();
    if by_name.len() != sources.len() {
        return None;
    }
    // 已知字面原生登记相撞时只作否决，绝不用缺少这条报告事实发布运行时权限。
    // 真正任一侧失配时，既有 DefaultSourcePair 仍按实际注册对象拒绝。
    let registry: &[(&str, &str)] = include!(concat!(env!("OUT_DIR"), "/runtime_registry.rs"));
    let native_roots: BTreeSet<_> = registry
        .iter()
        .map(|(name, _)| name.split('.').next().unwrap())
        .collect();
    let families: BTreeSet<_> = sources
        .iter()
        .filter_map(|s| s.name.split_once('.').map(|p| p.0))
        .filter(|name| !native_roots.contains(*name))
        .collect();
    if families.is_empty() {
        return None;
    }
    for (i, s) in sources.iter().enumerate() {
        let path = &s.resolved_source_path;
        if !path.is_absolute()
            || path
                .ancestors()
                .any(|p| crate::manifest_files::plain_metadata(p).is_err())
            || std::fs::read(path).ok()?.as_slice() != s.text.as_bytes()
        {
            return None;
        }
        if i == input {
            continue;
        }
        let mut prefix = String::new();
        let mut dir = root.to_path_buf();
        let mut components = s.name.split('.').peekable();
        while let Some(leaf) = components.next() {
            if leaf.is_empty() || !leaf.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
                return None;
            }
            if !prefix.is_empty() {
                prefix.push('.');
            }
            prefix.push_str(leaf);
            let (_, actual) = by_name.get(prefix.as_str())?;
            let package = actual.kind == SourceKind::Package;
            if components.peek().is_some() && !package {
                return None;
            }
            if !(package || actual.kind == SourceKind::ModuleFile)
                || !dirs.sole(&dir, leaf, package)
            {
                return None;
            }
            let expected = if package {
                dir.join(leaf).join("__init__.py")
            } else {
                dir.join(format!("{leaf}.py"))
            };
            if actual.resolved_source_path != expected {
                return None;
            }
            dir.push(leaf);
        }
    }

    Some(
        sources
            .iter()
            .enumerate()
            .filter_map(|(i, s)| {
                (s.name != "__main__" && families.contains(s.name.split('.').next().unwrap()))
                    .then_some(i)
            })
            .collect(),
    )
}
// 每个实际目录只扫描一次，避免深图每条边重复枚举目录。不可读/不可表示的目录不签发。
#[derive(Default)]
pub(super) struct DirectoryIndex(BTreeMap<PathBuf, Option<BTreeMap<String, Vec<String>>>>);
impl DirectoryIndex {
    pub(super) fn entries(&mut self, dir: &Path) -> Option<&BTreeMap<String, Vec<String>>> {
        self.0
            .entry(dir.to_path_buf())
            .or_insert_with(|| {
                let mut out: BTreeMap<String, Vec<String>> = BTreeMap::new();
                for file in dir.read_dir().ok()? {
                    let n = file.ok()?.file_name().into_string().ok()?;
                    let (stem, suf) = n.split_once('.').unwrap_or((&n, ""));
                    let suf = suf.to_ascii_lowercase();
                    if suf.is_empty()
                        || matches!(suf.as_str(), "py" | "pyc" | "so" | "pyd")
                        || suf.ends_with(".so")
                        || suf.ends_with(".pyd")
                    {
                        out.entry(stem.to_ascii_lowercase()).or_default().push(n);
                    }
                }
                Some(out)
            })
            .as_ref()
    }
    fn only(&mut self, dir: &Path, key: &str, chosen: &str) -> bool {
        self.entries(dir)
            .and_then(|m| m.get(&key.to_ascii_lowercase()))
            .is_some_and(|v| v.len() == 1 && v[0] == chosen)
    }
    fn sole(&mut self, dir: &Path, key: &str, package: bool) -> bool {
        if package {
            self.only(dir, key, key) && self.only(&dir.join(key), "__init__", "__init__.py")
        } else {
            self.only(dir, key, &format!("{key}.py"))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::test_temp::Root;
    #[test]
    fn only_complete_unique_physical_default_source_graphs_get_deployment_locations() {
        let root = Root::new("hard-aot-path");
        let entry = root.join("main.py");
        std::fs::create_dir_all(root.join("grove/room")).unwrap();
        for (path, source) in [
            ("main.py", "import grove.room.leaf, spare"),
            ("grove/__init__.py", ""),
            ("grove/room/__init__.py", ""),
            ("grove/room/leaf.py", "v=2"),
            ("spare.py", ""),
        ] {
            std::fs::write(root.join(path), source).unwrap();
        }
        let mut s = Session::default();
        s.default_source_state.aot_request = true;
        let (sources, index) = crate::modules::load_program(&mut s, &entry, &[]).unwrap();
        let roots = [entry.parent().unwrap().to_path_buf()];
        let selected = plan(&s, &sources, &roots, index).unwrap();
        for (i, source) in sources.iter().enumerate() {
            if source.name == "grove" || source.name.starts_with("grove.") {
                assert!(
                    selected
                        .module_location(i as u32)
                        .unwrap()
                        .ends_with(&source.logical_source)
                );
            } else {
                assert!(selected.module_location(i as u32).is_none());
            }
        }
        // 入口与无关普通文件不应变成有来源的模块。
        assert!(sources.iter().any(|x| x.name == "spare"));
        assert!(sources.iter().any(|x| x.name == "__main__"));
        assert!(plan(&s, &sources, &[roots[0].clone(), roots[0].clone()], index).is_none());
        std::fs::write(root.join("grove/room/leaf.abi3.so"), "not an extension").unwrap();
        assert!(plan(&s, &sources, &roots, index).is_none());
        std::fs::remove_file(root.join("grove/room/leaf.abi3.so")).unwrap();
        std::fs::write(root.join("grove/room/leaf.py"), "v=3").unwrap();
        assert!(plan(&s, &sources, &roots, index).is_none());
    }
}
