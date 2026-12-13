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
        instance: Some((owner.to_owned(), from.range)),
        direct: Default::default(),
        facade: false,
        explicit: false,
        names: Vec::new(),
    })
}

pub(super) fn register(info: &ModuleInfo, leaves: &Leaves, globals: &mut GlobalScope) {
    if !info.instance_capabilities.package_globals || info.package != info.name {
        return;
    }
    for plan in leaves.values() {
        if let Some((owner, range)) = &plan.instance
            && owner == &info.name
        {
            globals.star_imports.insert(*range, plan.clone());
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
