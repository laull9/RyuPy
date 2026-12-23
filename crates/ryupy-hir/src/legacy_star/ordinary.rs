//! 普通实例对仅认证实际绝对星号站点；导出键在运行期读取，不从赋值或包名推断。
use super::StarExports;
use ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_base::{StableStarRole, TextRange};
use ryupy_syntax::{ParsedModule, ast};

/// 两个顶层普通文件、不执行未证明的导入或动态回边；外部可正常在两次导入间改写名单。
pub fn ordinary_pair(
    owner: &ParsedModule,
    target: &str,
    source: &ParsedModule,
    from: &str,
) -> Option<StarExports> {
    if target == from
        || [target, from]
            .iter()
            .any(|n| n.is_empty() || n.contains('.') || *n == "__main__")
    {
        return None;
    }
    let sites: Vec<_> = ordinary_sites(owner)
        .filter(|(_, name)| *name == from)
        .map(|(range, _)| range)
        .collect();
    let [range] = sites.as_slice() else {
        return None;
    };
    for (module, site) in [(owner, Some(*range)), (source, None)] {
        let mut scan = Closed { site, valid: true };
        scan.visit_body(&module.module.body);
        if !scan.valid {
            return None;
        }
    }
    Some(StarExports {
        graph_sites: None,
        instance: Some((target.to_owned(), *range, StableStarRole::OrdinaryOwner)),
        direct: Default::default(),
        facade: false,
        explicit: false,
        names: Vec::new(),
    })
}

/// 仅读取真正星号语句以建立硬源码边；正式语法证明独立执行。
pub fn ordinary_sites(parsed: &ParsedModule) -> impl Iterator<Item = (TextRange, &str)> {
    parsed
        .module
        .body
        .iter()
        .flat_map(|stmt| match stmt {
            ast::Stmt::Try(t) => t.body.as_slice(),
            _ => std::slice::from_ref(stmt),
        })
        .filter_map(|stmt| {
            let ast::Stmt::ImportFrom(i) = stmt else {
                return None;
            };
            (i.level == 0
                && matches!(i.names.as_slice(),[a] if a.name.as_str()=="*" && a.asname.is_none()))
            .then(|| Some((i.range, i.module.as_ref()?.as_str())))
            .flatten()
        })
}

pub(super) struct Closed {
    pub(super) site: Option<TextRange>,
    pub(super) valid: bool,
}
impl<'a> Visitor<'a> for Closed {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::ImportFrom(i) if Some(i.range) == self.site => {}
            ast::Stmt::ImportFrom(_)
            | ast::Stmt::Import(_)
            | ast::Stmt::ClassDef(_)
            | ast::Stmt::With(_) => self.valid = false,
            ast::Stmt::FunctionDef(f)
                if !f.decorator_list.is_empty() || f.name.as_str().starts_with("__") =>
            {
                self.valid = false
            }
            _ => {}
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            // 首切不执行任意回调。print/globals 也不能从被遮蔽名称推导安全性，故不在这里放行。
            ast::Expr::Call(_)
            | ast::Expr::Await(_)
            | ast::Expr::Yield(_)
            | ast::Expr::YieldFrom(_)
            | ast::Expr::Attribute(_) => self.valid = false,
            ast::Expr::Name(n)
                if matches!(
                    n.id.as_str(),
                    "__getattr__" | "__path__" | "__import__" | "__builtins__" | "__class__"
                ) =>
            {
                self.valid = false
            }
            _ => {}
        }
        walk_expr(self, expr);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse(s: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let f = db.add("pair.py", s);
        let (p, ds) = ryupy_syntax::parse(f, s);
        assert!(ds.is_empty(), "{ds:?}");
        p
    }
    #[test]
    fn fixed_range_only_at_true_absolute_module_site() {
        let source = parse("first=3\n__all__=['first']+['first']\n");
        for body in [
            "from a import *",
            "try:\n from a import *\nexcept TypeError:\n pass",
        ] {
            let dst = parse(body);
            let proof = ordinary_pair(&dst, "b", &source, "a").unwrap();
            assert_eq!(
                proof.instance.unwrap().1,
                ordinary_sites(&dst).next().unwrap().0
            );
            assert!(proof.names.is_empty()); // 动态名单不能变成预发布槽
        }
        for bad in [
            "from .a import *",
            "if ok:\n from a import *",
            "class C:\n from a import *",
            "from a import *\nfrom a import *",
            "from z import *",
        ] {
            assert!(
                ordinary_pair(&parse(bad), "b", &source, "a").is_none(),
                "{bad}"
            );
        }
    }
    #[test]
    fn rejects_cycles_hooks_and_unproven_roles() {
        let target = parse("from leaf import *");
        for bad in [
            "import owner",
            "def reverse():\n import owner",
            "class T:\n pass",
            "def __getattr__(key):\n return 4",
            "__all__ = callback()",
            "from outsider import external",
        ] {
            assert!(
                ordinary_pair(&target, "owner", &parse(bad), "leaf").is_none(),
                "{bad}"
            );
        }
        for (o, s) in [
            ("leaf", "leaf"),
            ("__main__", "leaf"),
            ("pkg.own", "leaf"),
            ("dst", "pkg.leaf"),
        ] {
            assert!(ordinary_pair(&target, o, &parse("v=3"), s).is_none())
        }
    }
}
