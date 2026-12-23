//! 只接受实际源映射，原 HIR 负责完整函数体，先行初始化效果由源码和最终 MIR 分开核验。
use super::*;
use ryupy_base::mixed_fromlist::MixedFrom;
use ryupy_syntax::ast;
pub(super) fn check(s: &Session, sources: &[SourceModule], roots: &[PathBuf]) -> Result<Pair> {
    let name = s
        .experimental_qualified_origins
        .as_ref()
        .context("无认证根")?;
    ensure!(
        roots.len() == 1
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
    let base = std::path::absolute(&roots[0])?;
    ensure!(base == base.canonicalize()?, "跨层搜索根不是规范路径");
    let proof = crate::origin_graph::collect(sources, s, &base, name)?;
    let mut packages = BTreeSet::new();
    let mut dag = BTreeMap::new();
    for (&i, origin) in &proof.modules {
        let m = &sources[i];
        let package = m.kind == SourceKind::Package;
        let class = ryupy_hir::legacy_star::qualified_initializer(&m.parsed, package)
            .context("源初始化器效果未证明")?;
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
            let src = &sources[row.target].name;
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
            sites.push(row.target);
        }
        let leaves = ranges
            .into_iter()
            .filter_map(|(k, v)| {
                Some((
                    k,
                    ryupy_hir::legacy_star::qualified_sites(&m.name, sites.len() as u32, v)?,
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
    let owner = proof.root;
    let endpoints = dag.keys().copied().filter(|i| *i != owner).collect();
    Ok(Pair {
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
                    let root_fn = p.modules[root].init;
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
