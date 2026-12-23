
/// 仅试验编译器的两个完整文件。独立重解析；不是“任意 .error”授权。
#[cfg(feature = "late-error-proof")]
pub(crate) fn packed_site(parsed: &ParsedModule, source: &str) -> Option<ryupy_base::TextRange> {
    use ryupy_syntax::ast;
    let original = include_str!(concat!(env!("GITHUB_WORKSPACE"), "/tests/validation/ordered_error/case/subject.py"));
    let excerpt = include_str!(concat!(env!("GITHUB_WORKSPACE"), "/tests/validation/ordered_error_native/case/subject.py"));
    let (fresh, d) = ryupy_syntax::parse(parsed.file, source);
    if !d.is_empty() || fresh.module != parsed.module { return None; }
    let [ast::Stmt::Import(import), ast::Stmt::FunctionDef(def)] = &parsed.module.body[..] else { return None };
    let [alias] = &import.names[..] else { return None };
    let guard = match &def.body[..] {
        [ast::Stmt::Try(g), ast::Stmt::Return(_)] if source == original && g.handlers.len() == 2 => g,
        [ast::Stmt::If(_), ast::Stmt::Try(g)] if source == excerpt && g.handlers.len() == 1 => g,
        _ => return None,
    };
    let ast::ExceptHandler::ExceptHandler(first) = &guard.handlers[0];
    let ast::Expr::Attribute(attr) = first.type_.as_deref()? else { return None };
    let ast::Expr::Name(name) = attr.value.as_ref() else { return None };
    if name.id.as_str() != alias.name.as_str() || attr.attr.as_str() != "error" || guard.is_star
        || def.is_async || !def.decorator_list.is_empty() || first.name.is_some() || alias.asname.is_some()
    {
        return None;
    }
    Some(attr.range)
}
