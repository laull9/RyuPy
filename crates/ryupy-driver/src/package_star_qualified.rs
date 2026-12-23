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
        .or(s.experimental_origin_values.as_ref())
        .or(s.experimental_origin_registry_tree.as_ref())
        .or(s.experimental_origin_package_fromlist.as_ref())
        .or(s.experimental_origin_module_values.as_ref())
        .context("无认证根")?;
    ensure!(
        [
            &s.experimental_qualified_origins,
            &s.experimental_origin_native_names,
            &s.experimental_origin_lineage,
            &s.experimental_origin_registry,
            &s.experimental_origin_parents,
            &s.experimental_origin_values,
            &s.experimental_origin_registry_tree,
            &s.experimental_origin_module_values,
            &s.experimental_origin_package_fromlist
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
    let module_values = s.experimental_origin_module_values.is_some();
    let package_fromlist = s.experimental_origin_package_fromlist.is_some() || module_values;
    let registry_tree = s.experimental_origin_registry_tree.is_some() || package_fromlist;
    let value_flow = s.experimental_origin_values.is_some() || registry_tree;
    let ancestor_search = s.experimental_origin_parents.is_some() || value_flow;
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
        let value_sites = origin
            .sites
            .iter()
            .filter(|s| matches!(s.target, crate::origin_graph::Target::Binding))
            .map(|s| s.statement)
            .collect();
        let module_sites = origin
            .sites
            .iter()
            .filter(|s| matches!(s.target, crate::origin_graph::Target::Object(_, _)))
            .map(|s| s.statement)
            .collect();
        let class = ryupy_hir::legacy_star::qualified_initializer(
            &m.parsed,
            package,
            &value_sites,
            &module_sites,
        )
        .map_err(|range| match range {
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
            if let crate::origin_graph::Target::Object(j, root) = row.target {
                let ast::Stmt::Import(stmt) = &m.parsed.module.body[row.statement] else {
                    anyhow::bail!("模块来源站点不是普通 import")
                };
                let a = stmt
                    .names
                    .iter()
                    .find(|a| [a.range.start().to_usize(), a.range.end().to_usize()] == row.bytes)
                    .context("别名真实执行位置不符")?;
                let n = a.name.as_str();
                let k = if root {
                    n.split('.').next()
                } else {
                    n.rsplit('.').next()
                }
                .context("无组件")?;
                let alias = a.asname.as_ref().map_or(k, |s| s.as_str());
                ensure!(
                    module_values
                        && n == sources[j].name
                        && root == (a.asname.is_none() && n.contains('.'))
                        && row.names == [(k.to_owned(), alias.to_owned())],
                    "普通 import 来源/绑定不符"
                );
                sites.push(j);
                ranges
                    .entry(n.to_owned())
                    .or_default()
                    .push((a.range, idx as u32));
                kinds.push(MixedFrom::Module {
                    root,
                    binding: [(k.into(), alias.into())],
                });
                continue;
            }
            if let crate::origin_graph::Target::Binding = row.target {
                let ast::Stmt::Assign(stmt) = &m.parsed.module.body[row.statement] else {
                    anyhow::bail!("来源操作不是赋值语句")
                };
                let keys = ryupy_hir::legacy_star::binding_names(stmt)
                    .context("来源和值目标身份不一致")?;
                ensure!(value_flow && keys == row.names, "值来源链与实际硬源不一致");
                sites.push(i);
                ranges
                    .entry(m.name.clone())
                    .or_default()
                    .push((stmt.range, idx as u32));
                kinds.push(MixedFrom::Copy(keys));
                continue;
            }
            let ast::Stmt::ImportFrom(stmt) = &m.parsed.module.body[row.statement] else {
                anyhow::bail!("实际 from 站点消失")
            };
            let src = match &row.target {
                crate::origin_graph::Target::Binding
                | crate::origin_graph::Target::Object(_, _) => unreachable!(),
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
        module_values,
        package_fromlist,
        registry_tree,
        value_flow,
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
#[path = "package_star_qualified_tests.rs"]
mod tests;
