//! 筛选可能命中的真实源（点分后缀只是优化，不构成权限）。每次调用仍按原始level/字面名解析。
use super::hard_package_locations::DirectoryIndex;
use crate::modules::{SourceKind, SourceModule};
use ryupy_syntax::ast::StmtImportFrom;
use std::collections::{BTreeMap, BTreeSet};
// 按真实成员建立一次后缀索引。后缀仅缩小枚举集合，每个成员仍需独立权威证明。
pub(super) struct Index<'a>(BTreeMap<&'a str, Vec<(&'a str, &'a SourceModule)>>);
impl<'a> Index<'a> {
    pub(super) fn new(owned: &BTreeMap<&'a str, &'a SourceModule>) -> Self {
        let mut map: BTreeMap<&str, Vec<(&str, &SourceModule)>> = BTreeMap::new();
        for (&name, &source) in owned {
            if source.kind == SourceKind::Package {
                map.entry("").or_default().push((name, source));
            }
            for (position, _) in name.match_indices('.') {
                map.entry(&name[position + 1..])
                    .or_default()
                    .push((name, source));
            }
        }
        Self(map)
    }
}
pub(super) fn certify(
    caller: &str,
    s: &StmtImportFrom,
    owned: &BTreeMap<&str, &SourceModule>,
    dirs: &mut DirectoryIndex,
    possible: &Index,
) -> Option<(ryupy_hir::HardNamedSite, BTreeSet<String>)> {
    let source = owned.get(caller)?;
    let raw = s.module.as_ref().map_or("", |n| n.as_str());
    let lexical = ryupy_hir::imports::absolute_module(
        s.module.as_ref().map(|n| n.as_str()),
        s.level,
        &source.package,
    )?;
    let mut sources = BTreeSet::new();
    let mut targets = BTreeMap::new();
    let members: Vec<_> = s.names.iter().map(|a| a.name.as_str().to_owned()).collect();
    if members
        .iter()
        .any(|k| k.is_empty() || !k.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_'))
    {
        return None;
    }
    for &(name, target) in possible.0.get(raw)? {
        let mut missing = BTreeSet::new();
        let mut children = BTreeSet::new();
        if target.kind == SourceKind::Package {
            let Some(entries) = target
                .resolved_source_path
                .parent()
                .and_then(|d| dirs.entries(d))
            else {
                continue;
            };
            if !members.iter().all(|k| {
                let sub = format!("{name}.{k}");
                if owned.contains_key(sub.as_str()) {
                    children.insert(sub);
                    true
                } else if !entries.contains_key(&k.to_ascii_lowercase()) {
                    missing.insert(k.clone());
                    true
                } else {
                    false
                }
            }) {
                continue;
            }
        }
        targets.insert(name.to_owned(), missing.into_iter().collect());
        sources.extend(children);
        let mut ancestor = name;
        loop {
            if !owned.contains_key(ancestor) {
                return None;
            }
            sources.insert(ancestor.to_owned());
            if let Some((p, _)) = ancestor.rsplit_once('.') {
                ancestor = p
            } else {
                break;
            }
        }
    }
    if !targets.contains_key(&lexical) {
        return None;
    }
    sources.insert(caller.to_owned());
    Some((
        ryupy_hir::HardNamedSite {
            module: lexical,
            members,
            absent: vec![],
            relative: Some(ryupy_hir::HardRelativeSite {
                level: s.level,
                raw: raw.to_owned(),
                targets,
            }),
        },
        sources,
    ))
}
