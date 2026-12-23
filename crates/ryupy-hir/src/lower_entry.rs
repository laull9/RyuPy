//! 不启用包键守卫的 HIR 入口。
use super::{Diagnostic, Module, ModuleInfo, ParsedModule};

pub fn lower_with_sites(
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
) -> (Module, Vec<Diagnostic>) {
    super::lower_with_factory(
        None,
        #[cfg(feature = "native-forward")]
        forward_sites,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
    )
}

/// 降级整个模块。即使有错误也返回一个结构完整的 `Module`。
///
/// `info` 由 driver 提供（模块名 / 包名 / 文件名），HIR 不读文件也不搜索模块；
/// 它只影响 `__name__` 等特殊变量、相对导入的绝对化以及诊断展示。
pub fn lower_module(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
) -> (Module, Vec<Diagnostic>) {
    lower_module_with_native_exceptions(parsed, info, source, &[])
}

/// driver 提供未被本地源码遮蔽的原生模块名；HIR 不做文件系统探测。
pub fn lower_module_with_native_exceptions(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
) -> (Module, Vec<Diagnostic>) {
    lower_module_with_stars(parsed, info, source, native_exceptions, &Default::default())
}

/// 只消费 driver 已经认证的本地 Legacy 叶子计划；单模块与实例入口仍保持显式诊断。
pub fn lower_module_with_stars(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
) -> (Module, Vec<Diagnostic>) {
    lower_legacy_source(parsed, info, source, native_exceptions, leaves, false)
}

/// 只有 driver 确认同图硬选入的普通 Legacy 包及全部祖先，才允许特定 if 测试。
pub fn lower_legacy_source(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
) -> (Module, Vec<Diagnostic>) {
    lower_with_sites(
        #[cfg(feature = "native-forward")]
        None,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
    )
}

/// 仅由上层对同一来源逐 AST 验证后传入；不从环境和模块名推断。
#[cfg(feature = "native-forward")]
#[derive(Debug)]
pub struct ForwardSites {
    pub compile: usize,
    pub exec: usize,
    pub merge: usize,
    pub payload: Vec<String>,
}

// 保留实例模块预检的早退路径；不要先改写类体或运行普通模块的名字分析。
pub(super) fn reject_instance_profile(
    direct: Option<crate::instance_factory::Site<'_>>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
) -> Option<(Module, Vec<Diagnostic>)> {
    if info.instance_globals {
        let diagnostics = if info.stock_thin_functions {
            crate::stock_thin::validate(parsed)
        } else if info.instance_capabilities.provider_namespace {
            crate::provider_namespace::validate_provider_namespace_aot(parsed)
        } else {
            crate::instance_globals::validate_profile(
                &parsed.module.body,
                parsed.file,
                info.instance_capabilities,
                !info.foreign_class_construction && !info.introspection_profile,
                direct,
            )
        };
        if !diagnostics.is_empty() {
            // 预检失败不继续降级：保留结构完整的空模块供诊断调用方使用。
            let mut empty = ParsedModule {
                file: parsed.file,
                module: parsed.module.clone(),
            };
            empty.module.body.clear();
            let (module, _) =
                lower_module_with_native_exceptions(&empty, info, source, native_exceptions);
            return Some((module, diagnostics));
        }
    }
    None
}

#[doc(hidden)]
#[allow(clippy::too_many_arguments)]
pub fn lower_with_factory(
    direct: Option<crate::instance_factory::Site<'_>>,
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
) -> (Module, Vec<Diagnostic>) {
    super::lower_with_file_role(
        direct,
        #[cfg(feature = "native-forward")]
        forward_sites,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
        false,
    )
}

#[doc(hidden)]
#[allow(clippy::too_many_arguments)]
pub fn lower_with_file_role(
    direct: Option<crate::instance_factory::Site<'_>>,
    #[cfg(feature = "native-forward")] forward_sites: Option<ForwardSites>,
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    native_exceptions: &[&str],
    leaves: &crate::legacy_star::Leaves,
    package_key_guards: bool,
    native_script: impl Into<crate::NativeFileRole>,
) -> (Module, Vec<Diagnostic>) {
    let role = native_script.into();
    let script_builtin = role.builtin
        && !info.instance_globals
        && !info.foreign_class_construction
        && info.name == "__main__"
        && info.package.is_empty();
    let script_package = role.package
        && !info.instance_globals
        && !info.foreign_class_construction
        && info.name == "__main__"
        && info.package.is_empty()
        && super::script_package::demanded(parsed);
    super::lower_profile(
        direct,
        #[cfg(feature = "native-forward")]
        forward_sites,
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
        (script_package, script_builtin),
    )
}

pub(super) fn validate_await_sites(
    module: &Module,
    info: &ModuleInfo,
    file: ryupy_base::FileId,
    diagnostics: &mut Vec<Diagnostic>,
) {
    use ryupy_base::Span;
    // await 的合法位置由 HIR 函数身份决定，不能让普通函数留下暂停边。
    for (_, function) in module.functions.iter() {
        if function.is_async_generator && info.introspection_profile {
            diagnostics.push(
                Diagnostic::error(
                    Span::new(file, function.range),
                    "异步生成器不支持 inspect profile",
                )
                .with_code("E0100"),
            );
        }
        if !function.is_coroutine {
            for (_, expression) in function.body.exprs.iter() {
                if matches!(expression.kind, crate::ExprKind::Await { .. }) {
                    diagnostics.push(
                        Diagnostic::error(
                            Span::new(file, expression.range),
                            "await 只能出现在 async 函数体内",
                        )
                        .with_code("E0100"),
                    );
                }
            }
        }
    }
}
