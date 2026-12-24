//! 实际内嵌Runtime的显式包能力证书；拒绝开发覆盖和同长度但不同的文件。
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::path::Path;

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Certificate {
    schema: u32,
    sdk: String,
    audit_source_sha256: String,
    pub(crate) runtime_sha256: String,
    native_names: Vec<String>,
    builtin_names: Vec<String>,
    actual_base: Vec<String>,
    methods: usize,
    bodies: usize,
    callers: usize,
    sites: usize,
    forwarded: usize,
    lru_token: u32,
    warn_token: u32,
    native_files_empty: bool,
    effect_contract: String,
}
pub(crate) fn hash_bytes(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
pub(crate) fn require() -> Result<Certificate> {
    ensure!(
        cfg!(all(
            target_os = "linux",
            target_arch = "x86_64",
            target_env = "gnu"
        )),
        "显式包静态注册根仅接受已审核Linux x64 GNU"
    );
    ensure!(
        std::env::var_os("RYUPY_RUNTIME_DIR").is_none(),
        "显式包静态注册根不接受外部Runtime覆盖"
    );
    let cert = serde_json::from_str::<Option<Certificate>>(include_str!(concat!(
        env!("OUT_DIR"),
        "/closed_native_registry.json"
    )))?
    .context("显式包静态注册根：本次编译器缺少可信实际Runtime证书")?;
    ensure!(
        cert.schema == 1
            && cert.sdk == ryupy_mir::CLOSED_PACKAGE_SDK
            && cert.audit_source_sha256 == ryupy_mir::CLOSED_PACKAGE_RUNTIME_SOURCE_SHA256
            && cert.effect_contract == "closed-native-package-plain-v1"
            && cert.methods == 8980
            && cert.bodies == 8839
            && cert.callers == 22
            && cert.sites == 71
            && cert.forwarded == 1
            && cert.lru_token == 100670767
            && cert.warn_token == 100672179
            && cert.native_files_empty
            && cert
                .native_names
                .iter()
                .map(String::as_str)
                .eq(ryupy_mir::CLOSED_PACKAGE_NATIVE_NAMES.iter().copied())
            && cert
                .builtin_names
                .iter()
                .map(String::as_str)
                .eq(ryupy_mir::CLOSED_PACKAGE_BUILTIN_NAMES.iter().copied())
            && cert.actual_base.iter().map(String::as_str).eq(
                ryupy_mir::CLOSED_PACKAGE_NATIVE_NAMES
                    .iter()
                    .copied()
                    .filter(|n| !matches!(*n, "inspect" | "gettext"))
            )
            && cert.runtime_sha256 == hash_bytes(crate::embedded_runtime::runtime_dll_bytes()),
        "显式包静态注册根：实际内嵌Runtime证书不一致"
    );
    Ok(cert)
}
pub(crate) fn require_exact_file(path: &Path, expected: &str) -> Result<()> {
    ensure!(
        crate::manifest_files::plain_metadata(path)?.is_file(),
        "显式包静态注册根：实际编译输入不是普通文件"
    );
    let bytes = std::fs::read(path)?;
    ensure!(
        hash_bytes(&bytes) == expected,
        "显式包静态注册根：实际编译输入字节身份不一致"
    );
    Ok(())
}
