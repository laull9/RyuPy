//! 顶层无显式字典的 exec：仅源码模块直属表达式语句，不按同名子函数、默认值或类体猜测。
use rustc_hash::FxHashSet;
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::{ParsedModule, ast};

pub fn has_module_top_exec(parsed: &ParsedModule) -> bool {
    !sites(&parsed.module.body, true).is_empty()
}
pub(crate) fn sites(body: &[ast::Stmt], enabled: bool) -> FxHashSet<TextRange> {
    if !cfg!(feature="native-exec-units") || !enabled || body.iter().any(|s|matches!(s,ast::Stmt::ImportFrom(v) if v.module.as_ref().is_some_and(|m|m.as_str()=="__future__"))){return Default::default()}
    body.iter()
        .filter_map(|s| {
            let ast::Stmt::Expr(s) = s else { return None };
            let ast::Expr::Call(c) = s.value.as_ref() else {
                return None;
            };
            let [ast::Expr::StringLiteral(raw)] = &*c.arguments.args else {
                return None;
            };
            let text = raw.value.to_str();
            (matches!(c.func.as_ref(),ast::Expr::Name(n) if n.id.as_str()=="exec")
                && c.arguments.keywords.is_empty()
                && text.is_ascii()
                && text.len() <= 16384
                && !text.contains(['\r', '\0']))
            .then_some(c.range())
        })
        .collect()
}
