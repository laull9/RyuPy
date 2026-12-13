
/// 默认入口永远不发试验凭据。
pub fn lower_legacy_source(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
) -> (Module, Vec<Diagnostic>) {
    super::lower_selected(parsed, info, source, native_exceptions, leaves, package_key_guards, None)
}

/// 只在隔离诊断中编译：拒绝时走原来的完整预检，不丢掉其它错误。
#[cfg(feature = "late-error-proof")]
pub fn lower_single_attribute(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
) -> (Module, Vec<Diagnostic>) {
    use ryupy_syntax::ast;
    let site = (|| {
        let expected = ryupy_base::InstanceCapabilities {
            relative_from_import: true, ordinary_name_handlers: true, ..Default::default()
        };
        if !info.instance_globals || !info.resolve_file_at_runtime
            || info.instance_capabilities != expected || info.foreign_class_construction
            || info.introspection_profile || info.stock_thin_functions
            || !info.package.is_empty() || info.file != format!("{}.py", info.name)
        {
            return None;
        }
        let (fresh, d) = ryupy_syntax::parse(parsed.file, source);
        if !d.is_empty() || fresh.module != parsed.module { return None; }
        let [ast::Stmt::Import(import), ast::Stmt::FunctionDef(def)] = &parsed.module.body[..]
            else { return None };
        let [alias] = &import.names[..] else { return None };
        let [ast::Stmt::Try(guard), ast::Stmt::Return(_)] = &def.body[..] else { return None };
        if def.is_async || guard.is_star || !def.decorator_list.is_empty() || alias.asname.is_some() {
            return None;
        }
        let [ast::ExceptHandler::ExceptHandler(first), ast::ExceptHandler::ExceptHandler(last)]
            = &guard.handlers[..] else { return None };
        let ast::Expr::Attribute(attr) = first.type_.as_deref()? else { return None };
        let ast::Expr::Name(name) = attr.value.as_ref() else { return None };
        if name.id.as_str() != alias.name.as_str() || attr.attr.as_str() != "error"
            || first.name.is_some() || !matches!(last.type_.as_deref(), Some(ast::Expr::Name(_)))
        {
            return None;
        }
        // 只授权这一处实际目标按实例 LEGB 读取；不要求或推断此时的对象身份。
        Some(attr.range)
    })();
    super::lower_selected(parsed, info, source, native_exceptions, &Default::default(), false, site)
}
