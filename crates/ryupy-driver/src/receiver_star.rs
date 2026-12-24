//! 仅显式真实普通星号闭图：发布者和接收者各自签发实例域。旧自动/静态/provider能力不迁移。
use crate::{
    Session, module_environments,
    modules::{SourceKind, SourceModule},
};
use ryupy_base::{Diagnostic, Span, TextRange};
use ryupy_hir::ReceiverStarSite;
use ryupy_syntax::ast;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::PathBuf,
};

pub(crate) struct Receiver<'a> {
    index: usize,
    source: &'a SourceModule,
    sites: Vec<ReceiverStarSite>,
    direct_globals: bool,
}
impl Receiver<'_> {
    pub(crate) fn direct_globals(&self) -> bool {
        self.direct_globals
    }
    pub(crate) fn matches(&self, index: usize, source: &SourceModule) -> bool {
        index == self.index && std::ptr::eq(source, self.source)
    }
}
/// 实际已匹配一个或多个真实接收语句的普通源；不提供direct globals或静态def权限。
pub(crate) struct Publisher<'a> {
    index: usize,
    source: &'a SourceModule,
    consumers: BTreeSet<(usize, usize)>,
}
impl Publisher<'_> {
    pub(crate) fn matches(&self, index: usize, source: &SourceModule) -> bool {
        self.index == index && std::ptr::eq(self.source, source) && !self.consumers.is_empty()
    }
}
#[derive(Default)]
pub(crate) struct Plan<'a> {
    receivers: BTreeMap<usize, Receiver<'a>>,
    publishers: BTreeMap<usize, Publisher<'a>>,
}
impl<'a> Plan<'a> {
    pub(crate) fn receiver(&self, index: usize) -> Option<&Receiver<'a>> {
        self.receivers.get(&index)
    }
    pub(crate) fn publisher(&self, index: usize) -> Option<&Publisher<'a>> {
        self.publishers.get(&index)
    }
    pub(crate) fn sites(&self, index: usize) -> &[ReceiverStarSite] {
        self.receiver(index).map_or(&[], |r| r.sites.as_slice())
    }
    pub(crate) fn indices(&self) -> impl Iterator<Item = usize> + '_ {
        self.receivers.keys().chain(self.publishers.keys()).copied()
    }
    pub(crate) fn direct_indices(&self) -> impl Iterator<Item = usize> + '_ {
        self.receivers
            .iter()
            .filter_map(|(index, request)| request.direct_globals.then_some(*index))
    }
    pub(crate) fn is_empty(&self) -> bool {
        self.receivers.is_empty()
    }
    pub(crate) fn select(
        sess: &mut Session,
        sources: &'a [SourceModule],
        entry: usize,
        roots: &[PathBuf],
        direct: &[usize],
        incompatible: bool,
    ) -> anyhow::Result<Self> {
        if !sess.experimental_native_star_receiver {
            return Ok(Self::default());
        }
        let Some(plan) = Self::prove(sess, sources, entry, roots, direct, incompatible) else {
            return reject(
                sess,
                &sources[entry],
                "普通动态星号缺少真实封闭接收站点或源实例资格",
            );
        };
        Ok(plan)
    }
    fn prove(
        sess: &Session,
        sources: &'a [SourceModule],
        entry: usize,
        roots: &[PathBuf],
        direct: &[usize],
        incompatible: bool,
    ) -> Option<Self> {
        if incompatible
            || roots.len() != 1
            || !module_environments::default_direct_allowed(sess)
            || sess.instance_direct_globals
            || sess.instance_owned_closures
            || sess.discover_owned_closures
            || sess.experimental_package_globals
            || sess.experimental_instance_star_source.is_some()
            || sess.experimental_instance_star_overlap
            || sess.experimental_instance_star_plan.is_some()
            || sess.native_aot_package
            || sess.require_cil_import_plan
            || sess.omit_compiled_sources
            || sources.len() > 128
        {
            return None;
        }
        let root = roots[0].canonicalize().ok()?;
        let mut names = BTreeMap::new();
        let mut plan = Self::default();
        let mut imports = BTreeMap::<usize, BTreeSet<usize>>::new();
        for (i, s) in sources.iter().enumerate() {
            if !crate::ordinary_source::eligible(sess, s)
                || !crate::ordinary_source::physical(s)
                || s.resolved_source_path.parent() != Some(root.as_path())
                || !s.package.is_empty()
                || (i == entry && s.kind != SourceKind::Entry)
                || (i != entry
                    && (s.kind != SourceKind::ModuleFile
                        || s.name.contains('.')
                        || s.name == "__main__"
                        || !std::fs::symlink_metadata(root.join(&s.name))
                            .is_err_and(|error| error.kind() == std::io::ErrorKind::NotFound)))
                || std::fs::read(&s.resolved_source_path).ok()?.as_slice() != s.text.as_bytes()
                || names.insert(s.name.as_str(), i).is_some()
            {
                return None;
            }
            // 静态扫描只提供负面不确定证据；实际新权限仍来自真实硬源及链接站点。
            if !crate::source_scan::collect(&s.parsed, "")
                .dynamic
                .is_empty()
            {
                return None;
            }
            let mut scan = Shape::default();
            use ast::visitor::Visitor;
            scan.visit_body(&s.parsed.module.body);
            if scan.other {
                return None;
            }
            if scan.stars != 0 {
                let request = ryupy_hir::ordinary_receiver_star_request(&s.parsed)?;
                if i == entry
                    || direct.contains(&i)
                    || request.sites().len() != scan.stars
                    || request.sites().len() > 128
                {
                    return None;
                }
                plan.receivers.insert(
                    i,
                    Receiver {
                        index: i,
                        source: s,
                        sites: request.sites().to_vec(),
                        direct_globals: request.direct_globals(),
                    },
                );
            }
        }
        if plan.is_empty() {
            return None;
        }
        for (i, s) in sources.iter().enumerate() {
            let edges = imports.entry(i).or_default();
            for request in ryupy_hir::imports::collect_all_imports(&s.parsed.module.body, "") {
                if let Some(target) = names.get(request.module.as_str()) {
                    edges.insert(*target);
                }
            }
            let targets: Vec<_> = plan
                .sites(i)
                .iter()
                .map(|site| Some((*names.get(site.source())?, site.ordinal())))
                .collect::<Option<_>>()?;
            for (target, ordinal) in targets {
                if target == i || target == entry || plan.receivers.contains_key(&target) {
                    return None;
                }
                let source = &sources[target];
                if direct.contains(&target) {
                    if !module_environments::direct_globals_candidate(sess, source) {
                        return None;
                    }
                } else {
                    // 不借DirectGlobals许可：真实发布需求只启用现有普通原生字典/普通Instance语法域。
                    if !ryupy_hir::validate_instance_aot_direct_globals(&source.parsed, false)
                        .is_empty()
                    {
                        return None;
                    }
                    let publisher = plan.publishers.entry(target).or_insert_with(|| Publisher {
                        index: target,
                        source,
                        consumers: BTreeSet::new(),
                    });
                    if !publisher.consumers.insert((i, ordinal)) {
                        return None;
                    }
                }
                edges.insert(target);
            }
        }
        // 不激活任何其它已有实例选择；已选 source 必须确为普通 DirectGlobals（而非旧角色）。
        if direct
            .iter()
            .any(|i| !module_environments::direct_globals_candidate(sess, &sources[*i]))
        {
            return None;
        }
        fn acyclic(
            i: usize,
            edges: &BTreeMap<usize, BTreeSet<usize>>,
            active: &mut BTreeSet<usize>,
            done: &mut BTreeSet<usize>,
        ) -> bool {
            if done.contains(&i) {
                return true;
            }
            if !active.insert(i) {
                return false;
            }
            if !edges[&i].iter().all(|j| acyclic(*j, edges, active, done)) {
                return false;
            }
            active.remove(&i);
            done.insert(i);
            true
        }
        let mut done = BTreeSet::new();
        if (0..sources.len()).any(|i| !acyclic(i, &imports, &mut BTreeSet::new(), &mut done)) {
            return None;
        }
        Some(plan)
    }

    pub(crate) fn link(
        &self,
        sources: &[SourceModule],
        mapping: &[Option<u32>],
        linked: &mut ryupy_mir::LinkedProgram,
    ) -> anyhow::Result<()> {
        if self.is_empty() {
            return Ok(());
        }
        anyhow::ensure!(
            linked.modules.len() == sources.len(),
            "动态接收闭图实际源码缺失"
        );
        let modules: Vec<_> = linked
            .modules
            .iter()
            .map(|(id, m)| (id, m.name.clone(), m.init, m.location.clone()))
            .collect();
        let resolve = |index: usize| -> anyhow::Result<_> {
            let position =
                mapping[index].ok_or_else(|| anyhow::anyhow!("动态接收未链接实际源"))? as usize;
            let (id, name, init, location) = modules
                .get(position)
                .ok_or_else(|| anyhow::anyhow!("动态接收链接索引无效"))?;
            let source = &sources[index];
            let actual = match location {
                ryupy_mir::ModuleLocation::SourceAbsolute(p) => {
                    source.resolved_source_path.to_str() == Some(p.as_str())
                }
                ryupy_mir::ModuleLocation::ExecutableRelative(p) => {
                    p == &format!("{}{}", crate::resources::PREFIX, source.logical_source)
                }
                _ => false,
            };
            anyhow::ensure!(name == &source.name && actual, "动态接收真实来源位置改变");
            Ok((*id, *init))
        };
        for (index, receiver) in &self.receivers {
            let (owner, init) = resolve(*index)?;
            for site in &receiver.sites {
                let target = sources
                    .iter()
                    .position(|s| s.name == site.source())
                    .ok_or_else(|| anyhow::anyhow!("动态星号硬源缺失"))?;
                linked
                    .receiver_star_sites
                    .push(ryupy_mir::ReceiverStarLink {
                        owner,
                        source: resolve(target)?.0,
                        init,
                        publisher: if let Some(proof) = self.publisher(target) {
                            anyhow::ensure!(
                                proof.matches(target, &sources[target])
                                    && proof.consumers.contains(&(*index, site.ordinal())),
                                "发布者未签发此实际接收站点"
                            );
                            ryupy_mir::ReceiverPublisherKind::DemandedNamespace
                        } else {
                            ryupy_mir::ReceiverPublisherKind::ExistingDirectGlobals
                        },
                        receiver_direct_globals: receiver.direct_globals,
                        ordinal: i64::try_from(site.ordinal())?,
                        start: i64::try_from(site.range().start().to_usize())?,
                        end: i64::try_from(site.range().end().to_usize())?,
                    });
            }
        }
        Ok(())
    }

    pub(crate) fn verify_plans(
        &self,
        sources: &[SourceModule],
        plans: &[module_environments::ModuleEnvironmentPlan<'_>],
    ) -> anyhow::Result<()> {
        for receiver in self.receivers.values() {
            anyhow::ensure!(
                receiver.matches(receiver.index, &sources[receiver.index])
                    && plans[receiver.index].instance_globals()
                    && plans[receiver.index].reason == "ordinary-receiver-star"
                    && plans[receiver.index].capabilities.direct_globals == receiver.direct_globals
                    && plans[receiver.index].definition_issuer.is_none(),
                "接收方真实Instance计划未消费站点权限"
            );
            for site in &receiver.sites {
                let mut found = sources
                    .iter()
                    .enumerate()
                    .filter(|(_, s)| s.name == site.source());
                let (i, _) = found
                    .next()
                    .ok_or_else(|| anyhow::anyhow!("缺少星号硬源"))?;
                let actual_publisher = if let Some(proof) = self.publisher(i) {
                    proof.matches(i, &sources[i])
                        && proof.consumers.contains(&(receiver.index, site.ordinal()))
                        && plans[i].reason == "ordinary-star-publisher"
                        && !plans[i].capabilities.direct_globals
                        && plans[i].definition_issuer.is_none()
                } else {
                    plans[i].reason == "ordinary-direct-globals"
                        && plans[i].capabilities.direct_globals
                };
                anyhow::ensure!(
                    found.next().is_none() && plans[i].instance_globals() && actual_publisher,
                    "星号发件方没有实际旧DirectGlobals或独立发布Instance计划"
                );
            }
        }
        Ok(())
    }
}
#[derive(Default)]
struct Shape {
    stars: usize,
    other: bool,
}
impl<'a> ast::visitor::Visitor<'a> for Shape {
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        match s {
            ast::Stmt::ClassDef(_) => self.other = true,
            ast::Stmt::ImportFrom(f) => {
                self.other |=
                    f.level != 0 || f.module.as_ref().is_some_and(|m| m.as_str().contains('.'))
            }
            ast::Stmt::Import(i) => {
                self.other |= i.names.iter().any(|a| a.name.as_str().contains('.'))
            }
            _ => {}
        }
        ast::visitor::walk_stmt(self, s);
    }
    fn visit_alias(&mut self, a: &'a ast::Alias) {
        if a.name.as_str() == "*" {
            self.stars += 1;
        }
        ast::visitor::walk_alias(self, a);
    }
}
pub(crate) fn reject<T>(
    sess: &mut Session,
    source: &SourceModule,
    reason: &str,
) -> anyhow::Result<T> {
    sess.diagnostics.push(
        Diagnostic::error(Span::new(source.parsed.file, TextRange::default()), reason)
            .with_code("E0100"),
    );
    Err(crate::HasErrors.into())
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    use ryupy_mir::{ModuleExecutionKind, validate::validate_linked_exports};
    #[test]
    fn receiver_exact_sites_and_roles_without_old_mode() {
        let root = crate::test_temp::Root::new("receiver-native-graph");
        for (name, content) in [
            ("entry.py", "import sink\nprint(sink.namespace())\n"),
            (
                "source.py",
                "one=1\n__all__=['one']+[]\ndef own():\n    return globals()\n",
            ),
            ("next.py", "two=2\ndef own():\n    return globals()\n"),
            (
                "sink.py",
                "one=None\nfrom source import *\nfrom next import *\nfrom source import *\ndef namespace():\n    return globals()\n",
            ),
        ] {
            std::fs::write(root.join(name), content).unwrap();
        }
        let entry = root.join("entry.py");
        assert!(crate::compile_linked(&mut Session::default(), &entry, &[], false, None).is_err());
        for aot in [false, true] {
            let mut sess = Session {
                experimental_native_star_receiver: true,
                ..Default::default()
            };
            let (mut program, _, _) =
                crate::compile_linked(&mut sess, &entry, &[], aot, None).unwrap();
            assert_eq!(
                program.modules[program.entry].execution,
                ModuleExecutionKind::LegacySingleton
            );
            assert_eq!(program.receiver_star_sites.len(), 3);
            assert!(validate_linked_exports(&program).is_ok());
            let original = program.receiver_star_sites.clone();
            program.receiver_star_sites[0].source = original[0].owner;
            assert!(validate_linked_exports(&program).is_err());
            program.receiver_star_sites = original.clone();
            program.receiver_star_sites[1].ordinal = 0;
            assert!(validate_linked_exports(&program).is_err());
            program.receiver_star_sites = original.clone();
            program.receiver_star_sites[1].start += 1;
            assert!(validate_linked_exports(&program).is_err());
            program.receiver_star_sites.clear();
            assert!(validate_linked_exports(&program).is_err());
            program.receiver_star_sites = original;
            assert!(validate_linked_exports(&program).is_ok());
        }
        let mut sess = Session {
            experimental_native_star_receiver: true,
            ..Default::default()
        };
        std::fs::write(
            root.join("source.py"),
            "one=1\nimport sink\ndef own():\n    return globals()\n",
        )
        .unwrap();
        assert!(crate::compile_linked(&mut sess, &entry, &[], false, None).is_err());
    }
    #[test]
    fn native_namespace_demand_does_not_invent_direct_globals() {
        let root = crate::test_temp::Root::new("receiver-publisher-demand");
        let write = |name: &str, text: &str| std::fs::write(root.join(name), text).unwrap();
        let entry = root.join("entry.py");
        write(
            "entry.py",
            "import sink,source\nprint(sink.read() is source.one)\n",
        );
        for source_direct in [false, true] {
            let mut source = "one=[]\n__all__=['one']+[]\ndef own():\n    return one\n".to_owned();
            if source_direct {
                source.push_str("def _source_namespace():\n    return globals()\n")
            }
            write("source.py", &source);
            for receiver_direct in [false, true] {
                let mut receiver = "from source import *\ndef read():\n    return one\n".to_owned();
                if receiver_direct {
                    receiver.push_str("def _receiver_namespace():\n    return globals()\n")
                }
                write("sink.py", &receiver);
                assert!(
                    crate::compile_linked(&mut Session::default(), &entry, &[], false, None)
                        .is_err()
                );
                for aot in [false, true] {
                    let mut sess = Session {
                        experimental_native_star_receiver: true,
                        ..Default::default()
                    };
                    let (mut p, _, _) =
                        crate::compile_linked(&mut sess, &entry, &[], aot, None).unwrap();
                    assert_eq!(p.receiver_star_sites.len(), 1);
                    let site = p.receiver_star_sites[0].clone();
                    assert_eq!(site.receiver_direct_globals, receiver_direct);
                    assert_eq!(
                        p.modules[site.owner].instance_capabilities.direct_globals,
                        receiver_direct
                    );
                    assert_eq!(
                        p.modules[site.source].instance_capabilities.direct_globals,
                        source_direct
                    );
                    assert_eq!(
                        site.publisher,
                        if source_direct {
                            ryupy_mir::ReceiverPublisherKind::ExistingDirectGlobals
                        } else {
                            ryupy_mir::ReceiverPublisherKind::DemandedNamespace
                        }
                    );
                    assert_eq!(
                        p.modules[site.source].environment_reason,
                        if source_direct {
                            "ordinary-direct-globals"
                        } else {
                            "ordinary-star-publisher"
                        }
                    );
                    assert_eq!(
                        p.modules[p.entry].execution,
                        ModuleExecutionKind::LegacySingleton
                    );
                    assert!(validate_linked_exports(&p).is_ok());
                    p.receiver_star_sites[0].receiver_direct_globals = !receiver_direct;
                    assert!(validate_linked_exports(&p).is_err());
                    p.receiver_star_sites[0] = site.clone();
                    p.receiver_star_sites[0].publisher = if source_direct {
                        ryupy_mir::ReceiverPublisherKind::DemandedNamespace
                    } else {
                        ryupy_mir::ReceiverPublisherKind::ExistingDirectGlobals
                    };
                    assert!(validate_linked_exports(&p).is_err());
                    p.receiver_star_sites[0] = site;
                    assert!(validate_linked_exports(&p).is_ok());
                }
            }
        }
        write("source.py", "one=[]\n__all__=['one']\n");
        let mut sess = Session {
            experimental_native_star_receiver: true,
            ..Default::default()
        };
        assert!(crate::compile_linked(&mut sess, &entry, &[], false, None).is_err());
    }
}
