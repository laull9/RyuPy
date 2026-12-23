//! 用户显式 wheel snapshot 与已有 AOT transaction 的独立入口（其它模式保持原路）。
use crate::{Artifacts, BuildOptions, Session, modules};
#[cfg(any(
    all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
    all(target_os = "macos", target_arch = "aarch64")
))]
use crate::{aot_layout, build_with_resources_inner, wheel_snapshot};
use anyhow::{Context, Result};
use std::path::Path;

/// 不透明本轮已认证 wheel 快照。不能由公开 API 构造认证权限。
#[derive(Default)]
pub struct WheelSnapshotState {
    #[cfg(any(
        all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
        all(target_os = "macos", target_arch = "aarch64")
    ))]
    pub(crate) plan: Option<wheel_snapshot::Plan>,
}
impl WheelSnapshotState {
    pub(crate) fn active(&self) -> bool {
        #[cfg(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        ))]
        {
            self.plan.is_some()
        }
        #[cfg(not(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        )))]
        {
            false
        }
    }
    pub(crate) fn metadata_payload(&self) -> Option<&str> {
        #[cfg(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        ))]
        if let Some(plan) = &self.plan {
            return plan.metadata_payload();
        }
        None
    }
    pub(crate) fn source_text(
        &self,
        name: &str,
        path: &Path,
        kind: modules::SourceKind,
    ) -> Result<Option<String>> {
        #[cfg(any(
            all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
            all(target_os = "macos", target_arch = "aarch64")
        ))]
        if let Some(plan) = &self.plan {
            return plan.source_text(name, path, kind);
        }
        let _ = (name, path, kind);
        Ok(None)
    }
}

pub(super) fn build(
    sess: &mut Session,
    opts: &BuildOptions,
    resource_request: Option<&Path>,
) -> Result<Artifacts> {
    let request = sess.wheel_resources.clone().context("缺 wheel lock 输入")?;
    anyhow::ensure!(
        opts.aot
            && resource_request.is_none()
            && opts.search_paths.is_empty()
            && sess.include_modules.is_empty()
            && sess.cpython_provider.is_none()
            && sess.cpython_modules.is_empty()
            && !sess.cpython_entry
            && sess.cpython_dynamic_modules.is_empty()
            && sess.cpython_native_components.is_none()
            && sess.bundle_data.is_none()
            && sess.distribution_metadata.is_none()
            && sess.native_locales.is_none()
            && sess.instance_modules.is_empty()
            && !sess.native_aot_package
            && !sess.detached_onefile
            && !sess.experimental_stock_module_namespaces
            && !sess.experimental_stock_thin_functions
            && !sess.wheel_snapshot_state.active(),
        "--wheel-resources 首切仅支持独立纯原生 AOT，无其他来源/资源选项"
    );
    #[cfg(not(any(
        all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
        all(target_os = "macos", target_arch = "aarch64")
    )))]
    {
        let _ = request;
        anyhow::bail!(
            "--wheel-resources 仅支持 Linux glibc x64 / macOS arm64，其他平台使用显式 --resources"
        );
    }
    #[cfg(any(
        all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"),
        all(target_os = "macos", target_arch = "aarch64")
    ))]
    {
        aot_layout::build(opts, |inner, owned| {
            let plan = wheel_snapshot::prepare(&request, owned, &inner.out_dir)?;
            let mut options = inner.clone();
            options.search_paths.push(plan.root().to_path_buf());
            plan.write_report(&inner.out_dir)?;
            sess.include_modules = plan.anchors();
            sess.wheel_snapshot_state.plan = Some(plan);
            let result = build_with_resources_inner(sess, &options, None, Some(owned));
            sess.wheel_snapshot_state = WheelSnapshotState::default();
            sess.include_modules.clear();
            result
        })
    }
}
