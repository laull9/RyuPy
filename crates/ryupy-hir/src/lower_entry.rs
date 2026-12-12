//! 不启用包键守卫的 HIR 入口。
use super::{Diagnostic, Module, ModuleInfo, ParsedModule, lower_legacy_source};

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
