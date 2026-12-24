//! 精确绝对语句的资格由物理模块图提供。类内与相对、星号语句保持旧路。
use std::collections::{BTreeMap, BTreeSet};
pub(super) type Sites = BTreeMap<(usize, usize), ryupy_hir::HardNamedSite>;
#[derive(Default)]
pub(super) struct Plan {
    pub(super) callers: BTreeMap<String, Sites>,
    pub(super) participants: BTreeSet<String>,
}
#[cfg(target_os = "linux")]
use crate::modules::{SourceKind, SourceModule};
#[cfg(target_os = "linux")]
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_stmt},
};
#[cfg(target_os = "linux")]
#[derive(Default)]
struct Scan<'a>(Vec<&'a ast::StmtImportFrom>);
#[cfg(target_os = "linux")]
impl<'a> Visitor<'a> for Scan<'a> {
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        match s {
            ast::Stmt::ClassDef(_) => return,
            ast::Stmt::ImportFrom(f)
                if (f.level > 0 || (f.module.is_some() && f.names.len() > 1))
                    && f.names.iter().all(|a| a.name.as_str() != "*") =>
            {
                self.0.push(f)
            }
            _ => {}
        }
        walk_stmt(self, s);
    }
}
#[cfg(target_os = "linux")]
fn scan(s: &SourceModule) -> Scan<'_> {
    let mut out = Scan::default();
    for stmt in &s.parsed.module.body {
        out.visit_stmt(stmt);
    }
    out
}
// 限定异常叶子只消费已在本图最终签发的真实具名相对站点。
#[cfg(target_os = "linux")]
pub(super) fn relative_sites_verified(source: &SourceModule, plan: &Plan) -> bool {
    scan(source).0.into_iter().filter(|s| s.level > 0).all(|s| {
        let Some(site) = plan
            .callers
            .get(&source.name)
            .and_then(|sites| sites.get(&(s.range.start().to_usize(), s.range.end().to_usize())))
        else {
            return false;
        };
        let raw = s.module.as_ref().map_or("", |n| n.as_str());
        let lexical = ryupy_hir::imports::absolute_module(
            s.module.as_ref().map(|n| n.as_str()),
            s.level,
            &source.package,
        );
        lexical.as_deref() == Some(site.module.as_str())
            && plan.participants.contains(&source.name)
            && site
                .members
                .iter()
                .map(String::as_str)
                .eq(s.names.iter().map(|a| a.name.as_str()))
            && site.relative.as_ref().is_some_and(|r| {
                r.level == s.level && r.raw == raw && r.targets.contains_key(&site.module)
            })
    })
}

#[cfg(target_os = "linux")]
pub(super) fn collect(sources: &[SourceModule]) -> Vec<(&str, &ast::StmtImportFrom)> {
    if sources.len() < 3 || !sources.iter().any(|s| s.kind == SourceKind::Package) {
        return vec![];
    }
    sources
        .iter()
        .flat_map(|s| scan(s).0.into_iter().map(move |i| (s.name.as_str(), i)))
        .collect()
}
#[cfg(target_os = "linux")]
pub(super) fn analyze(
    sources: &[SourceModule],
    raw: Vec<(&str, &ast::StmtImportFrom)>,
    selected: Option<&BTreeSet<usize>>,
) -> Plan {
    let mut plan = Plan::default();
    let Some(proof) = selected else { return plan };
    let owned: BTreeMap<_, _> = proof
        .iter()
        .map(|i| (sources[*i].name.as_str(), &sources[*i]))
        .collect();
    let mut dirs = crate::hard_package_locations::DirectoryIndex::default();
    let possible = raw
        .iter()
        .any(|(_, s)| s.level > 0)
        .then(|| super::hard_relative_sites::Index::new(&owned));
    for (caller, site) in raw {
        if site.level > 0 {
            if let Some((statement, endpoints)) = super::hard_relative_sites::certify(
                caller,
                site,
                &owned,
                &mut dirs,
                possible.as_ref().expect("relative site index"),
            ) {
                plan.participants.extend(endpoints);
                plan.callers.entry(caller.to_owned()).or_default().insert(
                    (site.range.start().to_usize(), site.range.end().to_usize()),
                    statement,
                );
            }
            continue;
        }
        let name = site.module.as_ref().unwrap().as_str();
        let Some(owner) = owned.get(name).filter(|o| o.kind == SourceKind::Package) else {
            continue;
        };
        let Some(dir) = owner.resolved_source_path.parent() else {
            continue;
        };
        let Some(entries) = dirs.entries(dir) else {
            continue;
        };
        let mut participants = BTreeSet::new();
        let mut absent = BTreeSet::new();
        let ok = site.names.iter().all(|a| {
            let key = a.name.as_str();
            if !key.is_ascii() || !key.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
                return false;
            }
            let sub = format!("{name}.{key}");
            if owned.contains_key(sub.as_str()) {
                participants.insert(sub);
                true
            } else if !entries.contains_key(&key.to_ascii_lowercase()) {
                absent.insert(key.to_owned());
                true
            } else {
                false
            }
        });
        if !ok {
            continue;
        }
        plan.participants.insert(name.to_owned());
        plan.participants.extend(participants);
        plan.callers.entry(caller.to_owned()).or_default().insert(
            (site.range.start().to_usize(), site.range.end().to_usize()),
            ryupy_hir::HardNamedSite {
                relative: None,
                module: name.to_owned(),
                members: site
                    .names
                    .iter()
                    .map(|a| a.name.as_str().to_owned())
                    .collect(),
                absent: absent.into_iter().collect(),
            },
        );
    }
    plan
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use crate::{Session, compile_linked_locations, test_temp::Root};
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    #[test]
    fn actual_absolute_statement_cannot_read_a_different_key_from_its_receipt() {
        let root = Root::new("hard-named-receipt");
        std::fs::create_dir_all(root.join("lake")).unwrap();
        for (path, data) in [
            (
                "app.py",
                "from lake import value, child\nprint(value, child.x)",
            ),
            ("lake/__init__.py", "value = 7"),
            ("lake/child.py", "x = 2"),
        ] {
            std::fs::write(root.join(path), data).unwrap();
        }
        let mut s = Session::default();
        let (mut p, _, _) =
            compile_linked_locations(&mut s, &root.join("app.py"), &[], true, None, false).unwrap();
        assert!(p.hard_named_sources.contains("lake.child"));
        assert!(ryupy_mir::validate::validate_linked_exports(&p).is_ok());
        let mut changed = false;
        'found: for (_, f) in p.functions.iter_mut() {
            for (_, block) in f.body.blocks.iter_mut() {
                for stmt in &mut block.stmts {
                    if let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::ReadHardNamedFromList),
                                args,
                            },
                        ..
                    } = stmt
                    {
                        args[1] = Operand::Const(Constant::Str("child".into()));
                        changed = true;
                        break 'found;
                    }
                }
            }
        }
        assert!(changed);
        assert!(
            ryupy_mir::validate::validate_linked_exports(&p)
                .unwrap_err()
                .iter()
                .any(|s| s.contains("具名导入"))
        );
    }
}
