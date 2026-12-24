//! 双层显式实验选项；不从环境变量、模块名称或已有 provider 凭据隐式开启。
use crate::{ModuleEnvironmentPolicy, Session};
use anyhow::Result;
use std::path::{Path, PathBuf};

pub(super) fn validate(
    sess: &Session,
    search_paths: &[PathBuf],
    resource_request: Option<&Path>,
) -> Result<()> {
    if sess.experimental_mixed_hard_families {
        anyhow::ensure!(
            cfg!(target_os = "linux")
                && sess.module_environment_policy == ModuleEnvironmentPolicy::CatalogOnly
                && sess.cpython_provider.is_none()
                && sess.cpython_provider_state.plan.is_none()
                && sess.cpython_native_components.is_none()
                && sess.cpython_modules.is_empty()
                && sess.cpython_dynamic_modules.is_empty()
                && !sess.cpython_entry
                && !sess.omit_compiled_sources
                && !sess.require_cil_import_plan
                && !sess.detached_onefile
                && sess.bundle_data.is_none()
                && sess.distribution_metadata.is_none()
                && sess.native_locales.is_none()
                && sess.instance_modules.is_empty()
                && !sess.instance_direct_globals
                && !sess.native_aot_package
                && !sess.experimental_package_globals
                && sess.experimental_instance_star_source.is_none()
                && sess.experimental_instance_star_plan.is_none()
                && !sess.experimental_instance_star_overlap
                && !sess.experimental_stock_module_namespaces
                && !sess.experimental_stock_thin_functions
                && !sess.trace_product_v1
                && !sess.fixed_binding_build
                && sess.include_modules.is_empty()
                && resource_request.is_none()
                && search_paths.is_empty(),
            "混合硬源实验仅支持单一普通原生硬源码图"
        );
        #[cfg(feature = "native-forward")]
        anyhow::ensure!(
            sess.frozen_forward_bank.is_none(),
            "混合硬源实验不组合冻结转发"
        );
        #[cfg(feature = "native-text-abi")]
        anyhow::ensure!(
            !sess.experimental_native_text_abi,
            "混合硬源实验不组合外来文本ABI"
        );
    }
    Ok(())
}
