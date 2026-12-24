//! 冻结普通callable的显式第一层：仅真实单文件声明叶子，不推导任意模块可写性。
use crate::{
    Session,
    module_environments::{self, ModuleEnvironmentPlan},
    modules::SourceModule,
};
use anyhow::{Result, ensure};
use std::path::PathBuf;

pub(super) fn validate(sess: &Session) -> Result<()> {
    if !sess.native_frozen_callables {
        return Ok(());
    }
    ensure!(
        cfg!(all(
            feature = "native-frozen-callable-bindings",
            target_os = "linux"
        )),
        "冻结公开函数试点仅支持显式Linux原生产物"
    );
    ensure!(
        module_environments::default_direct_allowed(sess)
            && sess.cpython_modules.is_empty()
            && sess.cpython_dynamic_modules.is_empty()
            && !sess.cpython_entry
            && !sess.require_cil_import_plan
            && !sess.omit_compiled_sources
            && !sess.native_aot_package
            && !sess.experimental_package_globals
            && !sess.experimental_instance_star_overlap
            && sess.experimental_instance_star_plan.is_none()
            && sess.experimental_instance_star_source.is_none()
            && !sess.instance_direct_globals,
        "冻结公开函数不能代替显式实例、provider或固定绑定的真实所有权"
    );
    #[cfg(feature = "native-forward")]
    ensure!(
        sess.frozen_forward_bank.is_none(),
        "冻结公开函数不接管显式forward来源"
    );
    Ok(())
}

pub(super) fn eligible(
    sess: &Session,
    source: &SourceModule,
    plan: &ModuleEnvironmentPlan<'_>,
    roots: &[PathBuf],
) -> bool {
    sess.native_frozen_callables
        && plan.execution == ryupy_mir::ModuleExecutionKind::LegacySingleton
        && !plan.automatic
        && crate::escaping_initialization::genuine(source, roots)
        // Actual 定义发布前不运行用户代码/不经外部模块回调；不靠名字猜稳定性。
        && ryupy_hir::declarations_only(&source.parsed)
}
