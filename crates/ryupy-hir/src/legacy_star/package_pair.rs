//! 以绑定到具体 package/source 的一级相对语句签发权限；不推断导出成员或根据第三方名字放行。
use super::StarExports;
use ryupy_base::StableStarRole;
use ryupy_syntax::{ParsedModule, ast, ast::visitor::Visitor};

/// 保留原单边公共接口；不会接受第二条语句。
pub fn package_pair(
    owner: &ParsedModule,
    name: &str,
    leaf: &ParsedModule,
    source: &str,
) -> Option<StarExports> {
    package_site(owner, name, leaf, &[source], 0)
}
pub fn package_site(
    owner: &ParsedModule,
    name: &str,
    leaf: &ParsedModule,
    requested: &[&str],
    index: usize,
) -> Option<StarExports> {
    let source = *requested.get(index)?;
    if !(1..=2).contains(&requested.len()) {
        return None;
    }
    let (parent, child) = source.rsplit_once('.')?;
    if parent != name
        || name.is_empty()
        || name.contains('.')
        || child.is_empty()
        || child == "__init__"
        || !crate::validate_package_aot_direct_globals(owner).is_empty()
    {
        return None;
    }
    let sites: Vec<_> = super::edges(owner, name).collect();
    if !sites
        .iter()
        .map(|(_, s)| s.as_str())
        .eq(requested.iter().copied())
    {
        return None;
    }
    let (range, actual) = sites.get(index)?.clone();
    if actual!=source || !owner.module.body.iter().any(|s|
        matches!(s,ast::Stmt::ImportFrom(i) if i.range==range && i.level==1 && i.module.as_ref().is_some_and(|m|m.as_str()==child)
            && matches!(&i.names[..],[a] if a.name.as_str()=="*" && a.asname.is_none()))) {return None;}
    if !closed_source(leaf) {
        return None;
    }
    Some(StarExports {
        graph_sites: None,
        instance: Some((
            name.to_owned(),
            range,
            if requested.len() == 2 {
                StableStarRole::PackageChainOwner
            } else {
                StableStarRole::PackagePairOwner
            },
        )),
        direct: Default::default(),
        facade: false,
        explicit: false,
        names: Vec::new(),
    })
}

/// 每个不同来源独立证明一次。不从导出名称或正文值推定来源可执行。
pub(super) fn closed_source(leaf: &ParsedModule) -> bool {
    // 数据源无自定义调用或其它导入；有 def 仍需标准 AOT 语法验证。无 def 只接受明确的数据语句。
    let mut closed = super::ordinary::Closed {
        site: None,
        valid: true,
    };
    closed.visit_body(&leaf.module.body);
    if !closed.valid {
        return false;
    }
    if leaf
        .module
        .body
        .iter()
        .any(|s| matches!(s, ast::Stmt::FunctionDef(_)))
    {
        if !crate::validate_instance_aot(leaf).is_empty() {
            return false;
        }
    } else if !leaf.module.body.iter().all(|s| {
        matches!(
            s,
            ast::Stmt::Pass(_) | ast::Stmt::Assign(_) | ast::Stmt::Expr(_)
        )
    }) || !crate::instance_ast_supported(
        leaf,
        ryupy_base::InstanceCapabilities {
            relative_from_import: true,
            ordinary_name_handlers: true,
            ..Default::default()
        },
    ) {
        return false;
    }
    true
}
