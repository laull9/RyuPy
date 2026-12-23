//! 显式顶层包/普通子文件星号端点。两者均为本次唯一物理硬源；不更改普通祖先及 Legacy 证明。
use crate::{
    Session,
    module_environments::ModuleEnvironmentPlan,
    modules::{self, SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use ryupy_base::StableStarRole as Role;
use ryupy_hir::legacy_star::Leaves;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::{Path, PathBuf},
};
#[path = "package_star_mixed.rs"]
mod mixed;
#[cfg(all(feature = "native-qualified-origins", target_os = "linux"))]
#[path = "package_star_qualified.rs"]
mod qualified;
struct DagNode {
    kinds: Option<Vec<ryupy_base::mixed_fromlist::MixedFrom>>,
    sites: Vec<usize>,
    leaves: Leaves,
    class: bool,
}
pub(super) struct Pair {
    qualified_packages: BTreeSet<usize>,
    pub(crate) owner: usize,
    endpoints: Vec<usize>,
    graph_order: Option<Vec<usize>>,
    dag: Option<BTreeMap<usize, DagNode>>,
    leaves: Leaves,
}
impl Pair {
    pub(super) fn origin_package(&self, i: usize) -> bool {
        self.qualified_packages.contains(&i)
    }
    pub(super) fn check(
        s: &Session,
        sources: &[SourceModule],
        roots: &[PathBuf],
    ) -> Result<Option<Self>> {
        if s.experimental_qualified_origins.is_some() {
            #[cfg(all(feature = "native-qualified-origins", target_os = "linux"))]
            return qualified::check(s, sources, roots).map(Some);
            #[cfg(not(all(feature = "native-qualified-origins", target_os = "linux")))]
            anyhow::bail!("缺少独立跨层来源实验构建");
        }
        let dag = s.experimental_package_star_dag.as_deref();
        let mixed = s.experimental_package_star_mixed.as_deref();
        ensure!(
            mixed.is_none() || (dag.is_none() && s.experimental_package_star_graph.is_none()),
            "不能混用混合/纯星号图"
        );
        let graph = s.experimental_package_star_graph.as_deref();
        ensure!(dag.is_none() || graph.is_none(), "不能混用图计划");
        let chosen: Vec<&str> = match (
            s.experimental_package_star.as_deref(),
            s.experimental_package_star_chain.as_deref(),
        ) {
            (None, None) if graph.is_some() || dag.is_some() || mixed.is_some() => vec![],
            (None, None) => return Ok(None),
            (Some(one), None) => vec![one],
            (None, Some(text)) => {
                let v: Vec<_> = text.split(',').collect();
                ensure!(
                    v.len() == 2 && v[0] != v[1],
                    "必须给出两个不同的有序直系端点"
                );
                v
            }
            _ => anyhow::bail!("有序两边和单边不能混用"),
        };
        ensure!(
            (graph.is_none() && dag.is_none() && mixed.is_none()) || chosen.is_empty(),
            "包星号选择不唯一"
        );
        ensure!(
            cfg!(all(feature = "native-ordinary-star", target_os = "linux"))
                && roots.len() == 1
                && crate::module_environments::default_direct_allowed(s)
                && !s.experimental_ordinary_star
                && !s.experimental_package_globals
                && !s.native_aot_package
                && s.experimental_instance_star_plan.is_none()
                && s.experimental_instance_star_source.is_none()
                && !s.instance_direct_globals
                && !s.experimental_instance_star_overlap,
            "包星号需要单根独立原生域"
        );
        let name = match graph.or(dag).or(mixed) {
            Some(n) => n,
            None => {
                chosen[0]
                    .rsplit_once('.')
                    .context("请选择包的直接普通源子模块")?
                    .0
            }
        };
        ensure!(
            !name.is_empty() && !name.contains(['.', ',']),
            "只支持已认证的顶层包接收方"
        );
        let endpoint = |n: &str, k: SourceKind| -> Result<(usize, &SourceModule)> {
            let mut it = sources.iter().enumerate().filter(|(_, m)| m.name == n);
            let (idx, m) = it.next().context("星号端点未被真实源码图加载")?;
            let tail = n.replace('.', "/");
            let expected = if k == SourceKind::Package {
                format!("{tail}/__init__.py")
            } else {
                format!("{tail}.py")
            };
            let (path, kind) = modules::resolve_in(roots, n).context("端点找不到真实解析分支")?;
            let absolute = std::path::absolute(path)?;
            ensure!(
                it.next().is_none()
                    && m.kind == k
                    && kind == k
                    && m.hard
                    && !m.candidate
                    && m.catalog.is_none()
                    && m.resource_discovery.is_none()
                    && m.parse_diagnostics.is_empty()
                    && m.package == name
                    && m.logical_source == format!("modules/{expected}")
                    && m.resolved_source_path == absolute
                    && absolute == absolute.canonicalize()?
                    && absolute.ends_with(Path::new(&expected))
                    && absolute == std::path::absolute(roots[0].join(&expected))?
                    && sources
                        .iter()
                        .filter(|v| v
                            .resolved_source_path
                            .canonicalize()
                            .is_ok_and(|p| p == absolute))
                        .count()
                        == 1
                    && std::fs::read(&absolute)? == m.text.as_bytes(),
                "包星号端点不是唯一同根硬源"
            );
            #[cfg(target_os = "linux")]
            {
                use std::os::unix::fs::MetadataExt;
                ensure!(
                    std::fs::symlink_metadata(absolute)?.nlink() == 1,
                    "包星号拒绝多重硬链接"
                )
            }
            Ok((idx, m))
        };
        let (owner, dest) = endpoint(name, SourceKind::Package)?;
        let mut leaves = Leaves::new();
        let mut endpoints = Vec::new();
        if mixed.is_some() {
            let nodes = super::package_star_pair::mixed::collect(
                owner,
                name,
                sources,
                &endpoint,
                &mut endpoints,
            )?;
            return Ok(Some(Self {
                qualified_packages: BTreeSet::new(),
                owner,
                endpoints,
                graph_order: None,
                dag: Some(nodes),
                leaves,
            }));
        }
        if dag.is_some() {
            let mut nodes = BTreeMap::new();
            let mut work = vec![owner];
            let mut seen = BTreeSet::from([owner]);
            let mut total = 0usize;
            while let Some(i) = work.pop() {
                let m = &sources[i];
                let (node, class) =
                    ryupy_hir::legacy_star::PackageGraph::dag(name, &m.name, &m.parsed)
                        .context("DAG 节点来源或初始化语法未证明")?;
                total += node.count() as usize;
                ensure!(
                    total <= ryupy_base::MAX_PACKAGE_STAR_SITES,
                    "超过 DAG 总边预算"
                );
                let mut ids = BTreeMap::new();
                let mut l = Leaves::new();
                for n in node.sources() {
                    let (j, _) = endpoint(n, SourceKind::ModuleFile)?;
                    if seen.insert(j) {
                        work.push(j);
                        endpoints.push(j);
                    }
                    ids.insert(n, j);
                    l.insert(n.to_owned(), node.dag_target(n).context("DAG 非法来源")?);
                }
                let sites = node.ordered_sources().into_iter().map(|n| ids[n]).collect();
                nodes.insert(
                    i,
                    DagNode {
                        kinds: None,
                        sites,
                        leaves: l,
                        class,
                    },
                );
            }
            let mut degrees: BTreeMap<_, usize> = nodes.keys().map(|i| (*i, 0)).collect();
            for n in nodes.values() {
                for t in &n.sites {
                    *degrees.get_mut(t).context("未知节点")? += 1;
                }
            }
            let mut work = vec![owner];
            let mut count = 0;
            while let Some(i) = work.pop() {
                count += 1;
                for t in &nodes[&i].sites {
                    let d = degrees.get_mut(t).context("未知边")?;
                    *d -= 1;
                    if *d == 0 {
                        work.push(*t);
                    }
                }
            }
            ensure!(count == nodes.len(), "拒绝循环 DAG");
            return Ok(Some(Self {
                qualified_packages: BTreeSet::new(),
                owner,
                endpoints,
                graph_order: None,
                dag: Some(nodes),
                leaves,
            }));
        }
        if graph.is_some() {
            let proof = ryupy_hir::legacy_star::PackageGraph::new(name, &dest.parsed)
                .context("包图需要静态直系星号语句的真实来源")?;
            let mut ids = std::collections::BTreeMap::new();
            for from in proof.sources() {
                let (id, src) = endpoint(from, SourceKind::ModuleFile)?;
                let leaf = proof
                    .leaf(from, &src.parsed)
                    .context("包图来源需要独立封闭的普通原生模块")?;
                endpoints.push(id);
                ids.insert(from, id);
                leaves.insert(from.to_owned(), leaf);
            }
            let order = proof
                .ordered_sources()
                .into_iter()
                .map(|n| ids.get(n).copied().context("源码站点缺少来源"))
                .collect::<Result<Vec<_>>>()?;
            return Ok(Some(Self {
                qualified_packages: BTreeSet::new(),
                owner,
                endpoints,
                leaves,
                dag: None,
                graph_order: Some(order),
            }));
        }
        for (index, child) in chosen.iter().copied().enumerate() {
            ensure!(
                child
                    .rsplit_once('.')
                    .is_some_and(|(p, k)| p == name && !k.is_empty()),
                "要求同一实际包的直接子模块"
            );
            let (id, src) = endpoint(child, SourceKind::ModuleFile)?;
            let site = ryupy_hir::legacy_star::package_site(
                &dest.parsed,
                name,
                &src.parsed,
                &chosen,
                index,
            )
            .context("真实包星号语句或来源 AST 不在显式合同内")?;
            endpoints.push(id);
            leaves.insert(child.to_owned(), site);
        }
        Ok(Some(Self {
            qualified_packages: BTreeSet::new(),
            owner,
            endpoints,
            dag: None,
            graph_order: None,
            leaves,
        }))
    }
    /// 由编译器源映射冻结实体 ID，绝不由待验证的 MIR 操作反推计划。
    pub(super) fn freeze(
        &self,
        p: &mut ryupy_mir::LinkedProgram,
        sources: &[SourceModule],
        map: &[Option<u32>],
    ) -> Result<()> {
        if self.dag.is_none() && self.graph_order.is_none() {
            return Ok(());
        }
        let emitted = p.modules.iter().collect::<Vec<_>>();
        let id = |i: usize| -> Result<ryupy_mir::ModuleId> {
            let index = map.get(i).and_then(|s| *s).context("包图端点未实际发射")? as usize;
            let (mid, m) = emitted.get(index).context("包图映射无对应链接模块")?;
            ensure!(
                m.name == sources[i].name && m.package == sources[i].package,
                "包图端点身份变化"
            );
            Ok(*mid)
        };
        if let Some(dag) = &self.dag {
            p.package_star_dag = Some(Box::new(ryupy_mir::PackageStarDag {
                root: id(self.owner)?,
                qualified: !self.qualified_packages.is_empty(),
                mixed: if dag[&self.owner].kinds.is_some() {
                    Some(
                        dag.iter()
                            .map(|(i, n)| {
                                Ok((id(*i)?, n.kinds.clone().context("混合节点缺来源种类")?))
                            })
                            .collect::<Result<_>>()?,
                    )
                } else {
                    None
                },
                nodes: dag
                    .iter()
                    .map(|(i, n)| {
                        Ok((
                            id(*i)?,
                            n.sites.iter().map(|s| id(*s)).collect::<Result<_>>()?,
                            n.class,
                        ))
                    })
                    .collect::<Result<_>>()?,
            }));
            return Ok(());
        }
        let order = self.graph_order.as_ref().context("缺站点")?;
        p.package_star_graph = Some(Box::new(ryupy_mir::PackageStarGraph {
            owner: id(self.owner)?,
            sites: order.iter().map(|i| id(*i)).collect::<Result<_>>()?,
        }));
        Ok(())
    }
    pub(super) fn shape(&self, plans: &mut [ModuleEnvironmentPlan]) {
        if let Some(d) = &self.dag {
            for (i, n) in d {
                let role = if !self.qualified_packages.is_empty() {
                    Role::QualifiedOrigin(n.sites.len() as u32)
                } else if n.kinds.is_some() {
                    Role::PackageMixedNode(n.sites.len() as u32)
                } else {
                    Role::PackageDagNode(n.sites.len() as u32)
                };
                if *i == self.owner || self.origin_package(*i) {
                    plans[*i].capabilities.stable_star = role;
                } else {
                    plans[*i] = ModuleEnvironmentPlan {
                        execution: ryupy_mir::ModuleExecutionKind::InstanceGlobals,
                        automatic: false,
                        reason: "explicit-package-star-dag".into(),
                        capabilities: ryupy_base::InstanceCapabilities {
                            stable_star: role,
                            relative_from_import: true,
                            ordinary_name_handlers: true,
                            aot_class_guards: n.class,
                            ..Default::default()
                        },
                    };
                }
            }
            return;
        }
        let two = self.endpoints.len() == 2;
        plans[self.owner].capabilities.stable_star = if let Some(order) = &self.graph_order {
            Role::PackageGraphOwner(order.len() as u32)
        } else if two {
            Role::PackageChainOwner
        } else {
            Role::PackagePairOwner
        };
        for (index, id) in self.endpoints.iter().copied().enumerate() {
            plans[id] = ModuleEnvironmentPlan {
                execution: ryupy_mir::ModuleExecutionKind::InstanceGlobals,
                automatic: false,
                reason: "explicit-package-star-leaf".into(),
                capabilities: ryupy_base::InstanceCapabilities {
                    stable_star: if self.graph_order.is_some() {
                        Role::PackageGraphLeaf
                    } else if two {
                        Role::PackageChainLeaf(index as u8)
                    } else {
                        Role::PackagePairLeaf
                    },
                    relative_from_import: true,
                    ordinary_name_handlers: true,
                    ..Default::default()
                },
            };
        }
    }
    // 对两个端点的注册相对锚点再核验一次，不能从目录或同名用户资源重新取得源码身份。
    pub(super) fn deployment(
        &self,
        sources: &[SourceModule],
        plan: Option<&crate::resources::ResourcePlan>,
    ) -> Result<()> {
        let plan = plan.context("包星号 AOT 缺冻结来源")?;
        ensure!(plan.claims.is_empty(), "包星号试点不附加外部资源");
        for i in std::iter::once(self.owner).chain(self.endpoints.iter().copied()) {
            let m = &sources[i];
            ensure!(
                plan.source_files.get(i) == Some(&m.resolved_source_path)
                    && plan
                        .source_bytes
                        .get(i)
                        .is_some_and(|b| b.as_slice() == m.text.as_bytes())
                    && plan.module_location(u32::try_from(i)?)
                        == Some(
                            format!("{}{}", crate::resources::PREFIX, m.logical_source).as_str()
                        ),
                "包星号 AOT 端点锚点或内容变化"
            );
        }
        Ok(())
    }
    pub(super) fn leaves(&self, index: usize) -> Option<&Leaves> {
        if let Some(d) = &self.dag {
            return d.get(&index).map(|n| &n.leaves);
        }
        (index == self.owner).then_some(&self.leaves)
    }
}
#[cfg(all(test, feature = "native-ordinary-star", target_os = "linux"))]
mod tests {
    use super::*;
    fn setup() -> crate::test_temp::Root {
        let root = crate::test_temp::Root::new("package-star-pair");
        std::fs::create_dir(root.join("box")).unwrap();
        for (file, code) in [
            ("entry.py", "import box"),
            (
                "box/__init__.py",
                "from .rows import *\ndef state():\n return globals()",
            ),
            ("box/rows.py", "v=3\n__all__=['v']"),
        ] {
            std::fs::write(root.join(file), code).unwrap();
        }
        root
    }
    #[test]
    fn role_tracks_real_package_leaf_and_canonical_source() {
        let root = setup();
        let mut session = Session {
            experimental_package_star: Some("box.rows".into()),
            ..Default::default()
        };
        let (mut p, _, _) =
            crate::compile_linked(&mut session, &root.join("entry.py"), &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        let (id, m) = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "box.rows")
            .unwrap();
        let init = m.init;
        p.modules[id].instance_capabilities.stable_star = Role::OrdinarySource;
        p.functions[init].instance_capabilities.stable_star = Role::OrdinarySource;
        assert!(ryupy_mir::validate::validate_linked_exports(&p).is_err());
        std::fs::hard_link(root.join("box/rows.py"), root.join("other.py")).unwrap();
        assert!(
            crate::compile_linked(&mut session, &root.join("entry.py"), &[], false, None).is_err()
        );
    }
    #[test]
    fn two_edges_follow_real_control_flow_and_reject_substituted_sources() {
        let root = setup();
        std::fs::write(root.join("box/next.py"), "v=4").unwrap();
        std::fs::write(
            root.join("box/__init__.py"),
            "from .rows import *\nfrom .next import *\ndef space():\n return globals()",
        )
        .unwrap();
        let mut s = Session {
            experimental_package_star_chain: Some("box.rows,box.next".into()),
            ..Default::default()
        };
        let (mut p, _, _) =
            crate::compile_linked(&mut s, &root.join("entry.py"), &[], false, None).unwrap();
        ryupy_mir::validate::validate_linked_exports(&p).unwrap();
        for (_, m) in p.modules.iter_mut() {
            let role = match m.instance_capabilities.stable_star {
                Role::PackageChainLeaf(0) => Role::PackageChainLeaf(1),
                Role::PackageChainLeaf(1) => Role::PackageChainLeaf(0),
                _ => continue,
            };
            m.instance_capabilities.stable_star = role;
            p.functions[m.init].instance_capabilities.stable_star = role;
        }
        // 实体集合和两条合法调用都存在，只篡改来源在执行路径中的序号。
        assert!(ryupy_mir::validate::validate_linked_exports(&p).is_err());
        for body in ["import box\nv=3", "class X:\n pass", "__all__=foreign()"] {
            std::fs::write(root.join("box/next.py"), body).unwrap();
            assert!(
                crate::compile_linked(&mut s, &root.join("entry.py"), &[], false, None).is_err()
            );
        }
    }
    #[test]
    fn unproven_child_or_cycle_are_not_authorized() {
        let root = setup();
        for bad in ["import box\nv=3", "class X:\n pass", "__all__=foreign()"] {
            std::fs::write(root.join("box/rows.py"), bad).unwrap();
            let mut s = Session {
                experimental_package_star: Some("box.rows".into()),
                ..Default::default()
            };
            assert!(
                crate::compile_linked(&mut s, &root.join("entry.py"), &[], false, None).is_err()
            );
        }
    }
}

#[cfg(all(test, feature = "native-ordinary-star", target_os = "linux"))]
mod graph_tests {
    use super::*;
    fn graph(count: usize) -> (crate::test_temp::Root, Session) {
        let r = crate::test_temp::Root::new("package-star-graph");
        std::fs::create_dir(r.join("tree")).unwrap();
        std::fs::write(r.join("entry.py"), "import tree").unwrap();
        for name in ["left", "right", "cross"] {
            std::fs::write(r.join(format!("tree/{name}.py")), "value=4").unwrap();
        }
        let mut body = String::from("def space():\n return globals()\n");
        for i in 0..count {
            let name = ["right", "left", "right", "cross"][i % 4];
            body.push_str(&format!("from .{name} import *\n"));
        }
        std::fs::write(r.join("tree/__init__.py"), body).unwrap();
        (
            r,
            Session {
                experimental_package_star_graph: Some("tree".into()),
                ..Default::default()
            },
        )
    }
    #[test]
    fn many_sizes_map_repeated_sources_to_different_sites() {
        for n in [1, 2, 3, 4, 5, 13, 37] {
            let (r, mut s) = graph(n);
            let (mut p, _, _) =
                crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).unwrap();
            ryupy_mir::validate::validate_linked_exports(&p).unwrap();
            let g = p.package_star_graph.as_mut().unwrap();
            assert_eq!(g.sites.len(), n);
            if n > 1 {
                g.sites.swap(0, 1);
                assert!(ryupy_mir::validate::validate_linked_exports(&p).is_err());
            }
        }
    }
    #[test]
    fn receiver_and_source_fail_closed() {
        let (r, mut s) = graph(4);
        let owner = r.join("tree/__init__.py");
        let saved = std::fs::read_to_string(&owner).unwrap();
        for suffix in [
            "if True:\n from .left import *",
            "other = __import__('tree.left')",
            "from ...right import *",
            "from .nested.leaf import *",
        ] {
            std::fs::write(&owner, format!("{saved}\n{suffix}")).unwrap();
            assert!(crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err());
        }
        std::fs::write(&owner, saved).unwrap();
        for body in ["import tree\nv=5", "__all__=unknown()", "class X:\n pass"] {
            std::fs::write(r.join("tree/cross.py"), body).unwrap();
            assert!(crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err());
        }
        s.experimental_package_star_graph = Some("tree.left".into());
        assert!(crate::compile_linked(&mut s, &r.join("entry.py"), &[], false, None).is_err());
    }
}

#[cfg(all(test, feature = "native-ordinary-star", target_os = "linux"))]
#[path = "package_star_dag_tests.rs"]
mod dag_tests;

#[cfg(all(test, feature = "native-ordinary-star", target_os = "linux"))]
#[path = "package_mixed_tests.rs"]
mod mixed_tests;
