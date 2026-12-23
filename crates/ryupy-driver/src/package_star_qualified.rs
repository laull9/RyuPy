//! 只接受实际源映射，原 HIR 负责完整函数体，先行初始化效果由源码和最终 MIR 分开核验。
use super::*;
use ryupy_base::mixed_fromlist::MixedFrom;
use ryupy_syntax::ast;
pub(super) fn check(
    s: &Session,
    sources: &[SourceModule],
    roots: &[PathBuf],
    packages_verified: &crate::default_package_globals::VerifiedPackages,
) -> Result<Pair> {
    let name = s
        .experimental_qualified_origins
        .as_ref()
        .or(s.experimental_origin_native_names.as_ref())
        .or(s.experimental_origin_lineage.as_ref())
        .or(s.experimental_origin_registry.as_ref())
        .or(s.experimental_origin_parents.as_ref())
        .context("无认证根")?;
    ensure!(
        [
            &s.experimental_qualified_origins,
            &s.experimental_origin_native_names,
            &s.experimental_origin_lineage,
            &s.experimental_origin_registry,
            &s.experimental_origin_parents
        ]
        .into_iter()
        .filter(|v| v.is_some())
        .count()
            == 1
            && roots.len() == 1
            && crate::module_environments::default_direct_allowed(s)
            && !s.experimental_ordinary_star
            && !s.experimental_package_globals
            && !s.native_aot_package
            && s.experimental_package_star.is_none()
            && s.experimental_package_star_graph.is_none()
            && s.experimental_package_star_dag.is_none()
            && s.experimental_package_star_chain.is_none()
            && s.experimental_package_star_mixed.is_none()
            && s.experimental_instance_star_plan.is_none()
            && s.experimental_instance_star_source.is_none()
            && !s.instance_direct_globals
            && !s.experimental_instance_star_overlap
            && !s.diagnostics.has_errors(),
        "跨层来源需要单独原生闭图"
    );
    // 裸文件名 entry.py 的 Path::parent() 是空路径，Python 的 sys.path[0] 在此处就是当前目录。
    let lexical = if roots[0].as_os_str().is_empty() {
        Path::new(".")
    } else {
        &roots[0]
    };
    let base = std::path::absolute(lexical)?;
    ensure!(base == base.canonicalize()?, "跨层搜索根不是规范路径");
    // 相对拼写只规范化 cwd，不追随入口别名；解析后的源文件与本次读取内容仍须一一对应。
    let entry = sources.first().context("没有真实文件入口")?;
    let actual = &entry.resolved_source_path;
    let record = s.sources.get(entry.parsed.file);
    use std::os::unix::fs::MetadataExt;
    ensure!(
        entry.kind == SourceKind::Entry
            && entry.name == "__main__"
            && entry.hard
            && !entry.candidate
            && entry.catalog.is_none()
            && entry.parse_diagnostics.is_empty()
            && actual.parent() == Some(base.as_path())
            && *actual == actual.canonicalize()?
            && *actual == std::path::absolute(&record.name)?
            && std::fs::symlink_metadata(actual)?.nlink() == 1
            && std::fs::read(actual)? == record.text.as_bytes()
            && record.text == entry.text,
        "入口文件来源不唯一"
    );
    let ancestor_search = s.experimental_origin_parents.is_some();
    let registry = s.experimental_origin_registry.is_some() || ancestor_search;
    let structural = s.experimental_origin_lineage.is_some() || (registry && name.contains('.'));
    if structural {
        // 在访问子树正文或根外来源以前，即要求每一级已通过原普通包合同，而不是用子树资格补签。
        for (dot, _) in name.match_indices('.') {
            ensure!(
                packages_verified
                    .indices()
                    .any(|i| sources[i].name == name[..dot]),
                "结构祖先未经独立的默认源码包验证：{}",
                &name[..dot]
            );
        }
    }
    let native = registry || structural || s.experimental_origin_native_names.is_some();
    let proof =
        crate::origin_graph::collect(sources, s, &base, name, native, structural, registry)?;
    ensure!(
        proof.lineage.iter().all(|i| packages_verified.contains(i)),
        "结构祖先未经独立的默认源码包验证"
    );
    let mut native_sites = BTreeMap::new();
    let mut packages = BTreeSet::new();
    let mut dag = BTreeMap::new();
    for (&i, origin) in &proof.modules {
        let m = &sources[i];
        let package = m.kind == SourceKind::Package;
        let class =
            ryupy_hir::legacy_star::qualified_initializer(&m.parsed, package).map_err(|range| {
                match range {
                    Some(span) => {
                        let byte = usize::from(span.start());
                        let line = m.text.as_bytes()[..byte]
                            .iter()
                            .filter(|b| **b == b'\n')
                            .count()
                            + 1;
                        anyhow::anyhow!(
                            "源初始化器效果未证明：{}:{} ({})",
                            m.resolved_source_path.display(),
                            line,
                            m.name
                        )
                    }
                    None => anyhow::anyhow!("源初始化器存在未证明的嵌套导入或动态操作：{}", m.name),
                }
            })?;
        let errors = ryupy_hir::validate_origin_aot(&m.parsed, package);
        ensure!(
            errors.is_empty(),
            "不支持的原生源码 {}：{:?}",
            m.name,
            errors
        );
        if package {
            packages.insert(i);
        }
        let mut kinds = Vec::new();
        let mut sites = Vec::new();
        let mut ranges = BTreeMap::<String, Vec<_>>::new();
        for (idx, row) in origin.sites.iter().enumerate() {
            let ast::Stmt::ImportFrom(stmt) = &m.parsed.module.body[row.statement] else {
                anyhow::bail!("实际 from 站点消失")
            };
            let src = match &row.target {
                crate::origin_graph::Target::Source(j) => {
                    sites.push(*j);
                    &sources[*j].name
                }
                crate::origin_graph::Target::NativeRequest(name) => {
                    native_sites.insert((i, idx), name.clone());
                    name
                }
            };
            let kind = if row.names.len() == 1 && row.names[0].0 == "*" {
                MixedFrom::Star
            } else if row.level != 0 && row.raw.is_none() {
                MixedFrom::Parent(row.names.clone())
            } else {
                MixedFrom::Named(row.names.clone())
            };
            ensure!(
                kind.names().len() <= 256
                    && kind
                        .names()
                        .iter()
                        .all(|(a, b)| MixedFrom::permits_key(a) && MixedFrom::permits_key(b)),
                "未证明命名站点"
            );
            ranges
                .entry(src.clone())
                .or_default()
                .push((stmt.range, idx as u32));
            kinds.push(kind);
        }
        let leaves = ranges
            .into_iter()
            .filter_map(|(k, v)| {
                Some((
                    k,
                    ryupy_hir::legacy_star::qualified_sites(&m.name, origin.sites.len() as u32, v)?,
                ))
            })
            .collect();
        dag.insert(
            i,
            DagNode {
                sites,
                kinds: Some(kinds),
                class,
                leaves,
            },
        );
    }
    ensure!(
        !registry || ancestor_search || native_sites.values().any(|t| t.contains('.')),
        "没有可证明的 dotted 原生命名站点"
    );
    let owner = proof.root;
    let endpoints = dag.keys().copied().filter(|i| *i != owner).collect();
    Ok(Pair {
        ancestor_search,
        occupied: if native_sites.values().any(|s| s.contains('.')) {
            proof.occupied
        } else {
            None
        },
        lineage: proof.lineage,
        native_sites,
        qualified_packages: packages,
        owner,
        endpoints,
        graph_order: None,
        dag: Some(dag),
        leaves: Leaves::new(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn built() -> ryupy_mir::LinkedProgram {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_star_qualified_functions/entry.py")
            .canonicalize()
            .unwrap();
        let mut sess = Session {
            experimental_qualified_origins: Some("umber".into()),
            ..Default::default()
        };
        crate::compile_linked(&mut sess, &path, &[], false, None)
            .unwrap()
            .0
    }
    #[test]
    fn self_fromlists_need_the_real_direct_node_and_same_owner() {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_star_self_children/entry.py")
            .canonicalize()
            .unwrap();
        for damage in ["node", "candidate", "path", "owner", "tag"] {
            let mut s = Session {
                experimental_qualified_origins: Some("shipyard".into()),
                ..Default::default()
            };
            let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
            let a = p
                .modules
                .iter()
                .find(|(_, m)| m.name == "shipyard.dock")
                .unwrap()
                .0;
            let g = p.package_star_dag.as_mut().unwrap();
            let root = g.root;
            assert_eq!(
                g.mixed
                    .as_ref()
                    .unwrap()
                    .iter()
                    .find(|(id, _)| *id == root)
                    .unwrap()
                    .1[0]
                    .names()
                    .len(),
                3
            );
            match damage {
                "node" => g.nodes.retain(|(id, _, _)| *id != a),
                "candidate" => p.candidate_modules.push("shipyard.dock".into()),
                "path" => {
                    p.modules[a].location =
                        ryupy_mir::ModuleLocation::SourceAbsolute("/wrong/dock.py".into())
                }
                "owner" => g.nodes.iter_mut().find(|(id, _, _)| *id == root).unwrap().1[0] = a,
                _ => {
                    let tags = &mut g
                        .mixed
                        .as_mut()
                        .unwrap()
                        .iter_mut()
                        .find(|(id, _)| *id == root)
                        .unwrap()
                        .1;
                    tags[0] = MixedFrom::Named(tags[0].names().to_vec());
                }
            }
            assert!(
                ryupy_mir::validate::validate_linked_exports(&p).is_err(),
                "{damage}"
            );
        }
    }
    #[test]
    fn active_parent_fromlists_need_separate_owner_direct_child_and_new_mode() {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_star_parent_children/entry.py")
            .canonicalize()
            .unwrap();
        for damage in ["old_mode", "child", "candidate", "path", "owner"] {
            let mut s = Session {
                experimental_origin_parents: Some("plaza".into()),
                ..Default::default()
            };
            let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
            ryupy_mir::validate::validate_linked_exports(&p).unwrap();
            let child = p
                .modules
                .iter()
                .find(|(_, m)| m.name == "plaza.first")
                .unwrap()
                .0;
            let reader = p
                .modules
                .iter()
                .find(|(_, m)| m.name == "plaza.hall.reader")
                .unwrap()
                .0;
            let g = p.package_star_dag.as_mut().unwrap();
            match damage {
                "old_mode" => g.ancestor_search = false,
                "child" => g.nodes.retain(|(id, _, _)| *id != child),
                "candidate" => p.candidate_modules.push("plaza.first".into()),
                "path" => {
                    p.modules[child].location =
                        ryupy_mir::ModuleLocation::SourceAbsolute("/other/first.py".into())
                }
                _ => {
                    g.nodes
                        .iter_mut()
                        .find(|(id, _, _)| *id == reader)
                        .unwrap()
                        .1[0] = reader
                }
            }
            assert!(
                ryupy_mir::validate::validate_linked_exports(&p).is_err(),
                "{damage}"
            );
        }
    }
    #[test]
    fn registry_requires_distinct_complete_project_root_and_native_request() {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_star_registry_package/entry.py")
            .canonicalize()
            .unwrap();
        for edit in ["root", "mode", "shadow", "candidate", "order", "third"] {
            let mut s = Session {
                experimental_origin_registry: Some("atlas".into()),
                ..Default::default()
            };
            let (mut p, _, _) = crate::compile_linked(&mut s, &path, &[], false, None).unwrap();
            ryupy_mir::validate::validate_linked_exports(&p).unwrap();
            let g = p.package_star_dag.as_mut().unwrap();
            let occ = g.registry_occupancy.as_mut().unwrap();
            assert!(occ.iter().any(|v| v == "atlas"));
            match edit {
                "root" => occ.retain(|v| v != "atlas"),
                "mode" => g.registry_occupancy = None,
                "shadow" => {
                    occ.push("urllib".into());
                    occ.sort();
                }
                "candidate" => p.candidate_modules.push("collections.hidden".into()),
                "order" => {
                    let v = occ[0].clone();
                    occ.insert(0, v);
                }
                _ => *g.native_sites.values_mut().next().unwrap() = "foo.bar.baz".into(),
            }
            assert!(
                ryupy_mir::validate::validate_linked_exports(&p).is_err(),
                "{edit}"
            );
        }
    }
    #[test]
    fn structural_ancestors_are_real_normal_packages_not_endpoint_members() {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_star_lineage_chain/entry.py")
            .canonicalize()
            .unwrap();
        for damage in ["order", "erase", "child", "cap", "file", "role"] {
            let mut sess = Session {
                experimental_origin_lineage: Some("harbor.basin.market".into()),
                ..Default::default()
            };
            let (mut p, _, _) = crate::compile_linked(&mut sess, &path, &[], false, None).unwrap();
            ryupy_mir::validate::validate_linked_exports(&p).unwrap();
            let dag = p.package_star_dag.as_mut().unwrap();
            let parent = dag.structural_ancestors[1];
            assert_eq!(
                dag.structural_ancestors
                    .iter()
                    .map(|i| p.modules[*i].name.as_str())
                    .collect::<Vec<_>>(),
                ["harbor", "harbor.basin"]
            );
            assert!(
                dag.structural_ancestors
                    .iter()
                    .all(|i| dag.nodes.iter().all(|(node, _, _)| node != i))
            );
            match damage {
                "order" => dag.structural_ancestors.swap(0, 1),
                "erase" => {
                    dag.structural_ancestors.remove(1);
                }
                "child" => dag.structural_ancestors[1] = dag.root,
                "cap" => p.modules[parent].instance_capabilities.package_globals = false,
                "file" => {
                    p.modules[parent].location = ryupy_mir::ModuleLocation::SourceAbsolute(
                        "/fake/harbor/basin/__init__.py".into(),
                    )
                }
                "role" => {
                    p.modules[parent].instance_capabilities.stable_star = Role::QualifiedOrigin(0)
                }
                _ => unreachable!(),
            }
            assert!(
                ryupy_mir::validate::validate_linked_exports(&p).is_err(),
                "{damage}"
            );
        }
    }
    #[test]
    fn native_sites_are_not_source_ids_or_authority_for_other_names() {
        for damage in ["key", "ordinal", "source", "erase", "inject", "mode"] {
            let path = Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../../tests/fixtures/native_star_interface_cold/entry.py")
                .canonicalize()
                .unwrap();
            let mut sess = Session {
                experimental_origin_native_names: Some("works".into()),
                ..Default::default()
            };
            let (mut p, _, _) = crate::compile_linked(&mut sess, &path, &[], false, None).unwrap();
            ryupy_mir::validate::validate_linked_exports(&p).unwrap();
            let dag = p.package_star_dag.as_mut().unwrap();
            let root = dag.root;
            let child = dag.nodes.iter().find(|(i, _, _)| *i != root).unwrap().0;
            assert_eq!(dag.native_sites.len(), 1);
            assert_eq!(dag.native_sites[&(root, 0)], "operator");
            assert_eq!(
                dag.nodes
                    .iter()
                    .find(|(i, _, _)| *i == root)
                    .unwrap()
                    .1
                    .as_slice(),
                &[child]
            );
            match damage {
                "key" => {
                    dag.mixed
                        .as_mut()
                        .unwrap()
                        .iter_mut()
                        .find(|(i, _)| *i == root)
                        .unwrap()
                        .1[0] = MixedFrom::Named(vec![("other".into(), "merge".into())]);
                }
                "ordinal" => {
                    dag.native_sites.insert((root, 2), "operator".into());
                }
                "source" => {
                    dag.native_sites.insert((root, 0), "works".into());
                }
                "erase" => dag.native_sites.clear(),
                "inject" => {
                    dag.native_sites.insert((child, 0), "operator".into());
                }
                "mode" => dag.qualified = false,
                _ => unreachable!(),
            }
            assert!(
                ryupy_mir::validate::validate_linked_exports(&p).is_err(),
                "{damage}"
            );
        }
    }
    #[test]
    fn link_checks_the_actual_registered_paths_functions_and_recipes() {
        use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
        for change in [
            "old_abi",
            "location",
            "cross_function",
            "context",
            "effect",
            "site",
        ] {
            let mut p = built();
            ryupy_mir::validate::validate_linked_exports(&p).unwrap();
            let (id, init) = p
                .modules
                .iter()
                .find(|(_, m)| m.name == "umber.layers.deep.producer")
                .map(|(i, m)| (i, m.init))
                .unwrap();
            match change {
                "old_abi" => p.package_star_dag.as_mut().unwrap().qualified = false,
                "location" => {
                    p.modules[id].location =
                        ryupy_mir::ModuleLocation::SourceAbsolute("/other/producer.py".into())
                }
                "cross_function" => {
                    let root = p.package_star_dag.as_ref().unwrap().root;
                    let marker = ryupy_mir::source_provenance::for_function(
                        &p.globals,
                        p.modules[root].init,
                    )
                    .unwrap();
                    // 故意换另一模块的真函数（同样捕获实例），不能靠排除模块入口冒充所有者证明。
                    let root_fn = p
                        .functions
                        .iter()
                        .find(|(i, f)| {
                            f.module_state_source
                                == Some(ryupy_mir::InstanceStateSource::FunctionParameter)
                                && ryupy_mir::source_provenance::for_function(&p.globals, *i)
                                    == Some(marker)
                        })
                        .map(|(i, _)| i)
                        .unwrap();
                    let mut found = false;
                    for (_, b) in p.functions[init].body.blocks.iter_mut() {
                        for st in &mut b.stmts {
                            if let Statement::Assign {
                                value: Rvalue::MakeFunction { func, .. },
                                ..
                            } = st
                            {
                                *func = root_fn;
                                found = true;
                            }
                        }
                    }
                    assert!(found);
                }
                "site" => {
                    let root = p.package_star_dag.as_ref().unwrap().root;
                    let init = p.modules[root].init;
                    let mut found = false;
                    for (_, b) in p.functions[init].body.blocks.iter_mut() {
                        for st in &mut b.stmts {
                            if let Statement::Eval(Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::InstanceImportMixedSite),
                                args,
                            }) = st
                            {
                                args[2] = Operand::Const(Constant::Str("wrong".into()));
                                found = true;
                            }
                        }
                    }
                    assert!(found);
                }
                _ => {
                    let f = &mut p.functions[init];
                    let b = &mut f.body.blocks[f.body.entry];
                    if change == "effect" {
                        b.stmts.push(Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceImportName),
                            args: vec![],
                        }));
                    } else {
                        b.stmts.push(Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceStoreName),
                            args: vec![
                                Operand::Const(Constant::Null),
                                Operand::Const(Constant::Str("bad".into())),
                                Operand::Const(Constant::I64(1)),
                            ],
                        }));
                    }
                }
            }
            assert!(
                ryupy_mir::validate::validate_linked_exports(&p).is_err(),
                "{change}"
            );
        }
    }
}
