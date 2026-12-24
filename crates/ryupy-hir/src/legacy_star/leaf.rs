//! 从普通源码模块的直属语句证明可用星号导出名单；不在编译时传播值。
use super::{Leaves, StarExports, allowed, literal, overlap};
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_expr, walk_stmt},
};
use std::collections::BTreeSet;

// 隐式导出只接受直线式、每个名字都真正赋值的模块。嵌套 global / 海象表达式也会
// 在看似简单的语法中改变模块键集合；保守拒绝，而不提升“可能绑定”为已绑定。
#[derive(Default)]
struct Indirect(bool);
impl<'a> Visitor<'a> for Indirect {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        if matches!(stmt, ast::Stmt::Global(_)) {
            self.0 = true;
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Named(_)) {
            self.0 = true;
        }
        walk_expr(self, expr);
    }
}

/// driver 保证来源为同次编译的非包 Legacy 文件。__all__ 在运行时再按实际序列复核。
pub fn plan(parsed: &ParsedModule) -> Option<StarExports> {
    scan(parsed, None).or_else(|| super::flow::plan(parsed, None))
}

/// 已认证同图普通源码的星号边可组合为另一普通文件的隐式导出；包的动态发布日志不参与。
pub fn plan_composed(parsed: &ParsedModule, package: &str, leaves: &Leaves) -> Option<StarExports> {
    scan(parsed, Some((package, leaves)))
        .or_else(|| super::flow::plan(parsed, Some((package, leaves))))
}

/// 仅在 driver 认证真实普通源后调用；旧已证明的路径优先，未按形状放宽原授权。
pub fn plan_annotated(
    parsed: &ParsedModule,
    package: &str,
    leaves: &Leaves,
    own_eager: bool,
) -> Option<StarExports> {
    super::flow::plan_annotated(parsed, Some((package, leaves)), own_eager)
}

fn scan(parsed: &ParsedModule, graph: Option<(&str, &Leaves)>) -> Option<StarExports> {
    let mut exports = None;
    for stmt in &parsed.module.body {
        if let ast::Stmt::Assign(assign) = stmt
            && matches!(&assign.targets[..], [ast::Expr::Name(n)] if n.id.as_str() == "__all__")
        {
            if exports.is_some() {
                return None;
            }
            exports = Some(literal(&assign.value)?);
        }
    }
    let explicit = exports.is_some();
    let mut reexported = false;
    let mut flow = false;
    let mut hidden_flow = false;
    let names = if let Some(names) = exports {
        names
    } else {
        let mut indirect = Indirect::default();
        indirect.visit_body(&parsed.module.body);
        if indirect.0 {
            return None;
        }
        let mut names = Vec::new();
        let mut seen = BTreeSet::new();
        let mut add = |name: &str| {
            if !name.starts_with('_') && seen.insert(name.to_owned()) {
                names.push(name.to_owned());
            }
        };
        for stmt in &parsed.module.body {
            match stmt {
                ast::Stmt::Pass(_) | ast::Stmt::Expr(_) => {}
                ast::Stmt::FunctionDef(def) => add(def.name.as_str()),
                ast::Stmt::ClassDef(def) => add(def.name.as_str()),
                ast::Stmt::Assign(assign) => {
                    for target in &assign.targets {
                        match target {
                            ast::Expr::Name(n) => add(n.id.as_str()),
                            // 属性/下标赋值本身不引入名字。若它们改变本模块形状，运行时拒绝。
                            ast::Expr::Attribute(_) | ast::Expr::Subscript(_) => {}
                            _ => return None,
                        }
                    }
                }
                ast::Stmt::AnnAssign(assign) if assign.value.is_some() => {
                    let ast::Expr::Name(n) = &*assign.target else {
                        return None;
                    };
                    add(n.id.as_str());
                }
                ast::Stmt::Import(i) => {
                    for a in &i.names {
                        add(a.asname.as_ref().map(|n| n.as_str()).unwrap_or_else(|| {
                            a.name.as_str().split('.').next().unwrap_or_default()
                        }));
                    }
                }
                ast::Stmt::ImportFrom(i)
                    if i.module.as_ref().is_none_or(|n| n.as_str() != "__future__") =>
                {
                    for a in &i.names {
                        if a.name.as_str() != "*" {
                            add(a.asname.as_ref().unwrap_or(&a.name).as_str());
                            continue;
                        }
                        let (package, leaves) = graph?;
                        let source = crate::imports::absolute_module(
                            i.module.as_ref().map(|n| n.as_str()),
                            i.level,
                            package,
                        )?;
                        let parent = leaves.get(&source)?;
                        if parent.facade
                            || parent.instance.is_some()
                            || parent.annotation_flow
                            || parent.deletion_flow
                        {
                            return None;
                        }
                        // 这里只建有序键集合：覆盖不改变首次插入位置，真实值仍在语句处逐项读取。
                        for key in &parent.names {
                            add(key);
                        }
                        reexported = true;
                        flow |= parent.flow;
                        hidden_flow |= parent.hidden_flow;
                    }
                }
                _ => return None,
            }
        }
        names
    };
    names.iter().all(|n| allowed(n)).then_some(StarExports {
        instance: None,
        // 星号可覆盖看似直接导入的名字，不能沿此中间层传递静态来源认证。
        direct: if explicit || reexported {
            Default::default()
        } else {
            overlap::direct(&parsed.module.body, None)
        },
        facade: false,
        flow,
        hidden_flow,
        annotation_flow: false,
        own_eager_annotations: false,
        deletion_flow: false,
        deleted_public: Default::default(),
        unpublished_annotations: Default::default(),
        explicit,
        names,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(src: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("bridge.py", src);
        let (module, diagnostics) = ryupy_syntax::parse(file, src);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        module
    }

    #[test]
    fn reexports_preserve_first_insertion_and_keep_no_import_origin_claim() {
        let sources = Leaves::from([
            (
                "p.left".into(),
                plan(&parse("__all__=['c','_private','v','c']")).unwrap(),
            ),
            ("p.right".into(), plan(&parse("v=2\nw=3")).unwrap()),
        ]);
        let src = parse("import v\nb=0\nfrom .left import *\nm=1\nfrom .right import *\nb=5");
        assert!(plan(&src).is_none());
        let proof = plan_composed(&src, "p", &sources).unwrap();
        assert_eq!(proof.names, ["v", "b", "c", "m", "w"]);
        assert!(proof.direct.is_empty());
        assert!(!proof.explicit && !proof.facade);
        assert!(plan_composed(&src, "other", &sources).is_none());
    }
}
