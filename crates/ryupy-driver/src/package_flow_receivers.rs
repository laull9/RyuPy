//! 仅签发实际闭图普通 Package 接收方的直属 flow 子叶冲突站点；物理锚不是导入授权。
use crate::modules::SourceModule;
#[cfg(target_os = "linux")]
use crate::{Session, legacy_star, modules::SourceKind};
use ryupy_hir::legacy_star::PackageFlowEdge;
use ryupy_mir::{LinkedProgram, PackageFlowSite};
use std::collections::BTreeMap;
#[cfg(target_os = "linux")]
use std::collections::BTreeSet;

#[derive(Default)]
pub(super) struct Plan {
    callers: BTreeMap<usize, Vec<PackageFlowEdge>>,
}

impl Plan {
    pub(super) fn for_module(&self, index: usize) -> &[PackageFlowEdge] {
        self.callers.get(&index).map_or(&[], Vec::as_slice)
    }

    pub(super) fn link(
        &self,
        sources: &[SourceModule],
        mapping: &[Option<u32>],
        linked: &mut LinkedProgram,
    ) -> anyhow::Result<()> {
        if self.callers.is_empty() {
            return Ok(());
        }
        let names: BTreeMap<_, _> = sources
            .iter()
            .enumerate()
            .map(|(i, s)| (s.name.as_str(), i))
            .collect();
        let modules: Vec<_> = linked
            .modules
            .iter()
            .map(|(id, module)| (id, module.name.clone()))
            .collect();
        let resolve = |index: usize| -> anyhow::Result<_> {
            let emitted =
                mapping[index].ok_or_else(|| anyhow::anyhow!("普通包流未链接实际源"))? as usize;
            let (id, name) = modules
                .get(emitted)
                .ok_or_else(|| anyhow::anyhow!("普通包流链接索引无效"))?;
            anyhow::ensure!(name == &sources[index].name, "普通包流链接名称与实际图不符");
            Ok(*id)
        };
        for (&index, sites) in &self.callers {
            let owner = resolve(index)?;
            for site in sites {
                let child = *names
                    .get(site.source.as_str())
                    .ok_or_else(|| anyhow::anyhow!("普通包流未链接直属源"))?;
                linked.package_flow_sites.push(PackageFlowSite {
                    owner,
                    source: resolve(child)?,
                    site: i64::try_from(site.range.start().to_usize())?,
                    raw: site.raw.clone(),
                    mode: site.mode,
                    keys: site.keys.clone(),
                    aliases: site.aliases.clone(),
                });
            }
        }
        Ok(())
    }
}

#[cfg(target_os = "linux")]
pub(super) fn requested(sources: &[SourceModule], stars: &legacy_star::Plans) -> bool {
    sources.iter().any(|s| {
        s.kind == SourceKind::Package
            && !ryupy_hir::legacy_star::package_flow_edges(
                &s.parsed,
                &s.package,
                stars.for_module(&s.name),
            )
            .is_empty()
    })
}

// 锚定方案本身没有硬链接证据；新接收方及其所有真实包祖先都核实际普通文件。
#[cfg(target_os = "linux")]
pub(super) fn plain_package(s: &SourceModule) -> bool {
    use std::os::unix::fs::MetadataExt;
    s.kind == SourceKind::Package
        && s.name == s.package
        && s.file == "__init__.py"
        && s.logical_source == format!("modules/{}/__init__.py", s.name.replace('.', "/"))
        && s.resolved_source_path.canonicalize().ok().as_ref() == Some(&s.resolved_source_path)
        && std::fs::symlink_metadata(&s.resolved_source_path)
            .is_ok_and(|m| m.is_file() && m.nlink() == 1)
}

#[cfg(target_os = "linux")]
pub(super) fn plan(
    sess: &Session,
    sources: &[SourceModule],
    stars: &legacy_star::Plans,
    selected: Option<&BTreeSet<usize>>,
) -> Plan {
    use crate::ordinary_source;
    let Some(selected) = selected else {
        return Plan::default();
    };
    let names: BTreeMap<_, _> = sources
        .iter()
        .enumerate()
        .map(|(i, s)| (s.name.as_str(), i))
        .collect();
    if names.len() != sources.len() {
        return Plan::default();
    }
    // 一旦是任何实际星号来源，仍只走原 facade/leaf/Instance 方案。
    let wanted: BTreeSet<_> = sources
        .iter()
        .flat_map(|s| ryupy_hir::legacy_star::edges(&s.parsed, &s.package).map(|(_, n)| n))
        .collect();
    let mut callers = BTreeMap::new();
    for &index in selected {
        let owner = &sources[index];
        if !ordinary_source::eligible(sess, owner)
            || !plain_package(owner)
            || wanted.contains(&owner.name)
        {
            continue;
        }
        if !crate::modules::package_prefixes(&owner.name)
            .iter()
            .all(|name| {
                names.get(name.as_str()).is_some_and(|&i| {
                    selected.contains(&i)
                        && ordinary_source::eligible(sess, &sources[i])
                        && plain_package(&sources[i])
                })
            })
        {
            continue;
        }
        let mut edges = ryupy_hir::legacy_star::package_flow_edges(
            &owner.parsed,
            &owner.package,
            stars.for_module(&owner.name),
        );
        edges.retain(|site| {
            names.get(site.source.as_str()).is_some_and(|&i| {
                let source = &sources[i];
                selected.contains(&i)
                    && source.kind == SourceKind::ModuleFile
                    && source.package == owner.name
                    && ordinary_source::eligible(sess, source)
                    && ordinary_source::physical(source)
            })
        });
        if !edges.is_empty() {
            callers.insert(index, edges);
        }
    }
    Plan { callers }
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use crate::{Session, compile_linked_locations, test_temp::Root};
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};

    #[test]
    fn actual_package_slot_site_and_same_physical_source_are_required() {
        let root = Root::new("package-flow-receiver");
        std::fs::create_dir_all(root.join("p")).unwrap();
        for (path, text) in [
            ("entry.py", "import p\nprint(p.key)\n"),
            (
                "p/__init__.py",
                "from .initial import value as key\nfrom .leaf import *\n",
            ),
            ("p/initial.py", "value=['old']\n"),
            ("p/leaf.py", "key=11\nabsent:int\n"),
        ] {
            std::fs::write(root.join(path), text).unwrap();
        }
        let entry = root.join("entry.py");
        let mut session = Session::default();
        let (mut linked, _, _) =
            compile_linked_locations(&mut session, &entry, &[], true, None, false).unwrap();
        assert_eq!(linked.package_flow_sites.len(), 1);
        let site = &linked.package_flow_sites[0];
        assert_eq!(linked.modules[site.owner].name, "p");
        assert_eq!(linked.modules[site.source].name, "p.leaf");
        assert_eq!(site.keys, vec!["key"]);
        assert_eq!(site.aliases, vec!["key"]);
        assert!(!linked.hard_named_sources.contains("p.leaf"));
        assert!(ryupy_mir::validate::validate_linked_exports(&linked).is_ok());
        let mut changed = false;
        'site: for (_, f) in linked.functions.iter_mut() {
            for (_, block) in f.body.blocks.iter_mut() {
                for stmt in &mut block.stmts {
                    if let Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::ImportPackageFlowStar),
                        args,
                    }) = stmt
                    {
                        args[1] = Operand::Const(Constant::I64(-1));
                        changed = true;
                        break 'site;
                    }
                }
            }
        }
        assert!(changed);
        assert!(
            ryupy_mir::validate::validate_linked_exports(&linked)
                .unwrap_err()
                .iter()
                .any(|e| e.contains("普通包流"))
        );
        std::fs::hard_link(root.join("p/leaf.py"), root.join("another.py")).unwrap();
        let mut denied = Session::default();
        assert!(compile_linked_locations(&mut denied, &entry, &[], true, None, false).is_err());
        assert!(
            denied
                .render_diagnostics(false)
                .contains("from ... import *")
        );
    }
}
