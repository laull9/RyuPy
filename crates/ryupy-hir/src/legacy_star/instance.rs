//! 捕获直系包首条隐式导入的位置，不预建导出槽，不把授权借给其它包或语句。
use super::{GlobalScope, Leaves, ParsedModule, StarExports, ast, edges};
use crate::ModuleInfo;

/// driver 另验硬源码与同次实例化方案；此处只签发精确相对边，不授予普通 Legacy 权限。
pub fn instance_edge(
    package: &ParsedModule,
    owner: &str,
    leaf: &ParsedModule,
    source: &str,
) -> Option<StarExports> {
    check(
        package,
        owner,
        leaf,
        source,
        ryupy_base::StableStarRole::None,
    )
}

/// 单条显式边可有纯前序。只消费原语句，不合成任何导出或旧值。
pub fn stable_instance_edge(
    package: &ParsedModule,
    owner: &str,
    leaf: &ParsedModule,
    source: &str,
) -> Option<StarExports> {
    check(
        package,
        owner,
        leaf,
        source,
        ryupy_base::StableStarRole::Owner,
    )
}

fn check(
    package: &ParsedModule,
    owner: &str,
    leaf: &ParsedModule,
    source: &str,
    role: ryupy_base::StableStarRole,
) -> Option<StarExports> {
    let (parent, child) = source.rsplit_once('.')?;
    if parent != owner || child.is_empty() || edges(leaf, owner).next().is_some() {
        return None;
    }
    // 拒绝初始化时显式回读包或自身。函数体内的延迟导入不是这条边的授权。
    if crate::imports::collect_imports(&leaf.module.body, owner)
        .iter()
        .any(|request| request.module == owner || request.module == source)
    {
        return None;
    }
    let mut body = package.module.body.iter();
    let mut first = body.next()?;
    if matches!(first, ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_))) {
        first = body.next()?;
    }
    if role == ryupy_base::StableStarRole::Owner {
        let mut seen = std::collections::BTreeSet::new();
        while let ast::Stmt::Assign(a) = first {
            let [ast::Expr::Name(target)] = &a.targets[..] else {
                return None;
            };
            let key = target.id.as_str();
            if key.starts_with('_')
                || !super::allowed(key)
                || key == child
                || !seen.insert(key)
                || !(matches!(
                    &*a.value,
                    ast::Expr::NumberLiteral(_)
                        | ast::Expr::StringLiteral(_)
                        | ast::Expr::NoneLiteral(_)
                ) || matches!(&*a.value, ast::Expr::List(list) if list.elts.is_empty()))
            {
                return None;
            }
            first = body.next()?;
        }
        if seen.is_empty() {
            return None;
        }
    }
    let ast::Stmt::ImportFrom(from) = first else {
        return None;
    };
    if from.level != 1
        || from.module.as_ref()?.as_str() != child
        || !matches!(&from.names[..], [a] if a.name.as_str()=="*" && a.asname.is_none())
        || edges(package, owner).count() != 1
    {
        return None;
    }
    Some(StarExports {
        graph_sites: None,
        instance: Some((owner.to_owned(), from.range, role)),
        direct: Default::default(),
        facade: false,
        explicit: false,
        names: Vec::new(),
    })
}

pub(super) fn register(info: &ModuleInfo, leaves: &Leaves, globals: &mut GlobalScope) {
    if !(info.instance_capabilities.stable_star == ryupy_base::StableStarRole::OrdinaryOwner
        && info.package.is_empty())
        && !(matches!(info.instance_capabilities.stable_star,ryupy_base::StableStarRole::PackageDagNode(n)|ryupy_base::StableStarRole::PackageMixedNode(n)|ryupy_base::StableStarRole::QualifiedOrigin(n) if n>0)
            && info
                .name
                .rsplit_once('.')
                .is_some_and(|(p, c)| p == info.package && !c.is_empty()))
        && (!info.instance_capabilities.package_globals || info.package != info.name)
    {
        return;
    }
    for plan in leaves.values() {
        if let Some((owner, range, role)) = &plan.instance
            && *role == info.instance_capabilities.stable_star
            && owner == &info.name
        {
            if let Some(sites) = &plan.graph_sites {
                for range in sites.keys() {
                    globals.star_imports.insert(*range, plan.clone());
                }
            } else {
                globals.star_imports.insert(*range, plan.clone());
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse(src: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("fixture.py", src);
        let (m, errors) = ryupy_syntax::parse(file, src);
        assert!(errors.is_empty());
        m
    }

    #[test]
    fn stable_edge_requires_a_pure_unique_prelude() {
        let leaf = parse("a=1");
        let check = |src: &str| stable_instance_edge(&parse(src), "box", &leaf, "box.catalog");
        let edge = "from .catalog import *";
        assert!(check(&format!("'doc'\na=3\nb=None\nc=[]\nd='ok'\n{edge}")).is_some());
        for pre in [
            "",
            "a=b",
            "a=work()",
            "a=1\na=2",
            "a=b=1",
            "a,b=1,2",
            "a=[1]",
            "import sys",
            "from .other import x",
            "from .other import *",
            "__all__=[]",
            "catalog=1",
            "x.y=4",
            "str=1",
            "if True:\n    a=2",
        ] {
            assert!(check(&format!("{pre}\n{edge}")).is_none(), "{pre}");
        }
    }

    #[test]
    fn only_first_direct_relative_star_and_no_upstream_star() {
        let leaf = parse("import sys as platform");
        let valid = parse("'doc'\nfrom .catalog import *\n__all__=['one']");
        assert!(instance_edge(&valid, "box", &leaf, "box.catalog").is_some());
        for bad in [
            "from box.catalog import *",
            "from ..catalog import *",
            "from .catalog import one",
            "from .catalog import *\nfrom .other import *",
            "one=1\nfrom .catalog import *",
        ] {
            assert!(instance_edge(&parse(bad), "box", &leaf, "box.catalog").is_none());
        }
        let cycle = parse("from . import back");
        assert!(instance_edge(&valid, "box", &cycle, "box.catalog").is_none());
        let chained = parse("from .other import *");
        assert!(instance_edge(&valid, "box", &chained, "box.catalog").is_none());
        assert!(instance_edge(&valid, "elsewhere", &leaf, "box.catalog").is_none());
    }
}
