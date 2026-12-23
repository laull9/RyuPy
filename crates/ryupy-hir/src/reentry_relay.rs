//! 只陈述当前源码初始化时的事实：单一无条件导入边，以及不运行外部代码的纯声明叶子。
use ryupy_syntax::{ParsedModule, ast};

/// 执行到失败时不能是其它语句/来源：允许多个同目标别名、空语句和文档字符串。
/// 不将 from/getattr、分支、异常处理或函数体的延期导入当作无条件执行。
pub fn transparent_import_target(parsed: &ParsedModule) -> Option<&str> {
    let mut target = None;
    for s in &parsed.module.body {
        match s {
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(e.value.as_ref(), ast::Expr::StringLiteral(_)) => {}
            ast::Stmt::Import(i) => {
                for alias in &i.names {
                    let n = alias.name.as_str();
                    if n.contains('.') || target.is_some_and(|old| old != n) {
                        return None;
                    }
                    target = Some(n);
                }
            }
            _ => return None,
        }
    }
    target
}

/// 这些语句不会运行用户代码或把当前模块/函数发布到外部；保留其原来的类型与冷登记。
/// 不是一般“不抛异常”证明。名称、注解等超出此列的表达式不按纯声明对待。
pub fn declarations_only(parsed: &ParsedModule) -> bool {
    fn inert(e: &ast::Expr) -> bool {
        matches!(
            e,
            ast::Expr::NoneLiteral(_)
                | ast::Expr::BooleanLiteral(_)
                | ast::Expr::NumberLiteral(_)
                | ast::Expr::StringLiteral(_)
                | ast::Expr::BytesLiteral(_)
                | ast::Expr::Name(_)
        )
    }
    parsed.module.body.iter().all(|s| match s {
        ast::Stmt::Pass(_) => true,
        ast::Stmt::Expr(e) => matches!(e.value.as_ref(), ast::Expr::StringLiteral(_)),
        ast::Stmt::Assign(a) => {
            a.targets.iter().all(|t| matches!(t, ast::Expr::Name(_))) && inert(&a.value)
        }
        ast::Stmt::FunctionDef(f) => {
            f.decorator_list.is_empty()
                && f.type_params.is_none()
                && f.returns.as_deref().is_none_or(inert)
                && f.parameters
                    .iter()
                    .all(|p| p.annotation().is_none_or(inert) && p.default().is_none_or(inert))
        }
        _ => false,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn inspect(src: &str) -> (Option<String>, bool) {
        let mut db = ryupy_base::SourceDb::default();
        let f = db.add("relay.py", src);
        let (p, ds) = ryupy_syntax::parse(f, src);
        assert!(ds.is_empty());
        (
            transparent_import_target(&p).map(str::to_owned),
            declarations_only(&p),
        )
    }
    #[test]
    fn only_unconditional_single_origin_imports_are_relays() {
        assert_eq!(
            inspect("'doc'\npass\nimport a as x, a as y\n"),
            (Some("a".into()), false)
        );
        for text in [
            "if flag:\n import a\n",
            "import a,b\n",
            "from a import x\n",
            "import a.b\n",
            "try:\n import a\nexcept ValueError:\n pass\n",
        ] {
            assert_eq!(inspect(text), (None, false));
        }
        assert_eq!(
            inspect("value=1\ndef typed(x:int)->int:\n import a\n return x\n"),
            (None, true)
        );
        assert_eq!(inspect("def f(x=callback()):\n pass\n"), (None, false));
    }
}
