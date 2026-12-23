//! 仅给真实解析为同一物理包目录的硬源码签发直接父子缓存读取资格；不增加可导入模块。
use crate::modules::{SourceKind, SourceModule};
use crate::{ModuleEnvironmentPolicy, Session};
use ryupy_mir::{LinkedProgram, ModuleExecutionKind, ModuleId};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

pub(crate) fn plan(
    sess: &Session,
    sources: &[SourceModule],
    linked: &LinkedProgram,
) -> Vec<(ModuleId, ModuleId)> {
    if sess.cpython_provider.is_some()
        || sess.cpython_provider_state.plan.is_some()
        || sess.experimental_stock_module_namespaces
        || sess.experimental_stock_thin_functions
        || sess.fixed_binding_build
        || !sess.instance_modules.is_empty()
        || sess.module_environment_policy != ModuleEnvironmentPolicy::CatalogOnly
    {
        return Vec::new();
    }
    let ordinary: BTreeMap<_, _> = linked
        .modules
        .iter()
        .filter_map(|(id, unit)| {
            (unit.execution == ModuleExecutionKind::LegacySingleton && unit.file_backed_by_global)
                .then_some((unit.name.as_str(), id))
        })
        .collect();
    let hard: BTreeMap<_, _> = sources
        .iter()
        .filter(|s| {
            !s.candidate
                && s.hard
                && s.catalog.is_none()
                && s.parse_diagnostics.is_empty()
                && ordinary.contains_key(s.name.as_str())
        })
        .map(|s| (s.name.as_str(), s))
        .collect();
    // 只看编译器已经选入图的命名 from，不根据它请求或发现任何新文件。
    let requested: BTreeSet<_> = hard
        .values()
        .flat_map(|s| ryupy_hir::imports::collect_all_imports(&s.parsed.module.body, &s.package))
        .filter_map(|r| {
            r.name
                .filter(|n| n != "*")
                .map(|n| format!("{}.{n}", r.module))
        })
        .collect();
    let mut verified = BTreeMap::new();
    let mut dirs = DirectoryIndex::default();
    let mut pairs = Vec::new();
    for name in requested {
        let Some((parent, _)) = name.rsplit_once('.') else {
            continue;
        };
        if !verify(&name, &hard, &mut verified, &mut dirs) {
            continue;
        }
        pairs.push((ordinary[parent], ordinary[name.as_str()]));
    }
    pairs
}

fn verify(
    name: &str,
    hard: &BTreeMap<&str, &SourceModule>,
    memo: &mut BTreeMap<String, bool>,
    dirs: &mut DirectoryIndex,
) -> bool {
    if let Some(result) = memo.get(name) {
        return *result;
    }
    let value = (|| {
        let s = *hard.get(name)?;
        let base = s.resolved_source_path.parent()?;
        let short = name.rsplit('.').next()?;
        let directory = match s.kind {
            SourceKind::Package
                if s.package == name && s.resolved_source_path.file_name()? == "__init__.py" =>
            {
                base.parent()?
            }
            SourceKind::ModuleFile if s.package == name.rsplit_once('.').map_or("", |x| x.0) => {
                base
            }
            _ => return None,
        };
        if let Some((owner, _)) = name.rsplit_once('.') {
            let p = hard.get(owner)?;
            if p.kind != SourceKind::Package
                || p.resolved_source_path.parent()? != directory
                || !verify(owner, hard, memo, dirs)
            {
                return None;
            }
        }
        // 选择真实目录项；包/模块、不同大小写、扩展或字节码有竞争时不签发。暖缓存不重新访问现场。
        if !s.resolved_source_path.is_absolute()
            || s.resolved_source_path
                .ancestors()
                .any(|p| crate::manifest_files::plain_metadata(p).is_err())
            || std::fs::read(&s.resolved_source_path).ok()?.as_slice() != s.text.as_bytes()
        {
            return None;
        }
        let expected = if s.kind == SourceKind::Package {
            directory.join(short).join("__init__.py")
        } else {
            directory.join(format!("{short}.py"))
        };
        if expected != s.resolved_source_path
            || !dirs.sole(directory, short, s.kind == SourceKind::Package)
        {
            return None;
        }
        Some(())
    })()
    .is_some();
    memo.insert(name.to_owned(), value);
    value
}
// 每个实际目录只扫描一次，避免深图每条边重复枚举目录。不可读/不可表示的目录不签发。
#[derive(Default)]
struct DirectoryIndex(BTreeMap<PathBuf, Option<BTreeMap<String, Vec<String>>>>);
impl DirectoryIndex {
    fn entries(&mut self, dir: &Path) -> Option<&BTreeMap<String, Vec<String>>> {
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
    fn edges(root: &Path) -> Vec<(String, String)> {
        let (program, _, _) = crate::compile_linked(
            &mut Session::default(),
            &root.join("main.py"),
            &[],
            false,
            None,
        )
        .unwrap();
        program
            .warm_source_pairs
            .iter()
            .map(|(p, c)| {
                (
                    program.modules[*p].name.clone(),
                    program.modules[*c].name.clone(),
                )
            })
            .collect()
    }
    #[test]
    fn actual_link_rejects_competing_locations_and_keeps_unrelated_ordinary_pairs() {
        let root = crate::test_temp::Root::new("warm-source-parent");
        let dir = root.join("deep");
        std::fs::create_dir_all(dir.join("sub")).unwrap();
        for (path, source) in [
            (
                "main.py",
                "from deep import sub, leaf\nfrom deep.sub import node\n",
            ),
            ("deep/__init__.py", ""),
            ("deep/sub/__init__.py", ""),
            ("deep/sub/node.py", ""),
            ("deep/leaf.py", ""),
        ] {
            std::fs::write(root.join(path), source).unwrap();
        }
        let entry = root.join("main.py");
        let r = entry.parent().unwrap();
        assert_eq!(
            edges(r),
            vec![
                ("deep".into(), "deep.leaf".into()),
                ("deep".into(), "deep.sub".into()),
                ("deep.sub".into(), "deep.sub.node".into())
            ]
        );
        std::fs::write(dir.join("sub.py"), "").unwrap();
        assert_eq!(edges(r), vec![("deep".into(), "deep.leaf".into())]);
        std::fs::write(dir.join("leaf.cpython-test.so"), "").unwrap();
        assert!(edges(r).is_empty());
    }
}
