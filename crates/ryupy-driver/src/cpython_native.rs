//! CPython 原生分发的平台身份、ABI 验证与搬迁重定位：
//! 集中管理 macOS arm64、Linux x64 与 Windows x64 的原生依赖封闭与二进制验证，
//! 拒绝开发机绝对引用与错架构/错版本库，保证分发目录可独立运行。

#![allow(dead_code)]

use anyhow::{Result, ensure};
use std::path::{Path, PathBuf};
use std::process::Command;

pub(crate) use platform_relocate::{macho_identity, macho_relocation_signature};
#[path = "cpython_platform.rs"]
mod platform;
#[path = "cpython_platform_abi.rs"]
mod platform_abi;
#[path = "cpython_platform_relocate.rs"]
mod platform_relocate;
#[path = "cpython_version.rs"]
pub(crate) mod version;

#[allow(dead_code)]
pub(crate) use platform::PlatformKind;
pub(crate) use version::PythonVersion;

/// 平台 C shim 动态库文件名。
pub(super) fn shim_name() -> &'static str {
    PlatformKind::current()
        .map(|p| p.shim_name())
        .unwrap_or_else(|_| match std::env::consts::OS {
            "macos" => "libryupy_cpython.dylib",
            "windows" => "ryupy_cpython.dll",
            _ => "libryupy_cpython.so",
        })
}

/// 平台固定 libpython 动态链接库文件名。
pub(super) fn library_name() -> &'static str {
    PlatformKind::current()
        .map(|p| match p {
            PlatformKind::MacOSArm64 => "libpython3.12.dylib",
            PlatformKind::WindowsX64 => "python312.dll",
            PlatformKind::LinuxX64 => "libpython3.12.so.1.0",
        })
        .unwrap_or_else(|_| match std::env::consts::OS {
            "macos" => "libpython3.12.dylib",
            "windows" => "python312.dll",
            _ => "libpython3.12.so.1.0",
        })
}

pub(super) fn library_name_for_version(version: &PythonVersion) -> Result<String> {
    Ok(PlatformKind::current()?.library_name_for_version(version))
}

/// 当前主机目标 RID。
pub(super) fn rid() -> Result<&'static str> {
    Ok(PlatformKind::current()?.rid())
}

/// 目标 Triple。
pub(super) fn target_triple() -> Result<&'static str> {
    Ok(PlatformKind::current()?.target_triple())
}

/// 固定上游构建 options（POSIX 为 pgo+lto，Windows 为 pgo）。
pub(crate) fn build_options() -> Result<&'static str> {
    Ok(PlatformKind::current()?.build_options())
}

/// 固定上游构建归档 URL。
pub(super) fn archive_url() -> Result<&'static str> {
    Ok(PlatformKind::current()?.archive_url())
}

/// 分发内核心库相对路径。
pub(super) fn library_relpath() -> Result<PathBuf> {
    Ok(PlatformKind::current()?.library_relpath())
}

pub(super) fn library_relpath_for_version(version: &PythonVersion) -> Result<PathBuf> {
    Ok(PlatformKind::current()?.library_relpath_for_version(version))
}

/// Python 运行时搜索路径。
pub(super) fn search_paths() -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.search_paths())
}

pub(super) fn search_paths_for_version(version: &PythonVersion) -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.search_paths_for_version(version))
}

/// site-packages 相对路径。
pub(crate) fn site_packages_relpath() -> Result<PathBuf> {
    Ok(PlatformKind::current()?.site_packages_relpath())
}

pub(crate) fn site_packages_relpath_for_version(version: &PythonVersion) -> Result<PathBuf> {
    Ok(PlatformKind::current()?.site_packages_relpath_for_version(version))
}

/// 标准库目录列表。
pub(crate) fn stdlib_dirs() -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.stdlib_dirs())
}

pub(crate) fn stdlib_dirs_for_version(version: &PythonVersion) -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.stdlib_dirs_for_version(version))
}

/// 候选版本头文件相对路径。
pub(super) fn header_relpaths() -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.header_relpaths())
}

pub(super) fn header_relpaths_for_version(version: &PythonVersion) -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.header_relpaths_for_version(version))
}

/// 必须复制的子目录名。
pub(super) fn copy_directories() -> Result<&'static [&'static str]> {
    Ok(PlatformKind::current()?.copy_directories())
}

/// 平台官方扩展模块文件后缀名。
pub(crate) fn extension_suffixes() -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.extension_suffixes())
}

pub(crate) fn extension_suffixes_for_version(version: &PythonVersion) -> Result<Vec<String>> {
    Ok(PlatformKind::current()?.extension_suffixes_for_version(version))
}

/// 系统证书策略描述。
pub(super) fn certificate_policy() -> Result<serde_json::Value> {
    Ok(PlatformKind::current()?.certificate_policy())
}

/// 平台原生依赖白名单。
pub(super) fn system_dependencies() -> &'static [&'static str] {
    PlatformKind::current()
        .map(|p| p.system_dependencies())
        .unwrap_or_else(|_| &["/usr/lib/", "/System/Library/Frameworks/"])
}

/// 验证给定的目标 Triple 是否合法且与当前平台匹配。
pub(super) fn validate_target_triple(triple: &str) -> Result<()> {
    let current_triple = target_triple()?;
    ensure!(
        triple == current_triple,
        "CPython 上游构建元数据 target_triple 错配：元数据为 {triple}，当前平台预期为 {current_triple}"
    );
    Ok(())
}

/// 运行期预检：核查基础发行目录中的 libpython 文件完整性与机器架构（Mach-O arm64 / ELF x86_64 / PE x64）。
pub(super) fn preflight_version(root: &Path, version: &PythonVersion) -> Result<()> {
    let platform = PlatformKind::current()?;
    let lib_name = platform.library_name_for_version(version);
    let lib_path = match platform {
        PlatformKind::MacOSArm64 | PlatformKind::LinuxX64 => root.join("lib").join(&lib_name),
        PlatformKind::WindowsX64 => root.join(&lib_name),
    };
    ensure!(
        lib_path.is_file(),
        "CPython 发行缺少 libpython：{}",
        lib_path.display()
    );

    // 严密核验机器架构（64 位与特定指令集），绝不通过跳过检查掩盖错配
    platform_abi::check_architecture(&lib_path, platform.rid())?;

    // macOS 下若 lipo 可用，额外进行二次双重确认
    if platform == PlatformKind::MacOSArm64 {
        if let Ok(output) = Command::new("lipo").arg("-archs").arg(&lib_path).output() {
            ensure!(
                output.status.success()
                    && String::from_utf8_lossy(&output.stdout)
                        .split_whitespace()
                        .any(|arch| arch == "arm64"),
                "CPython libpython 架构不是 arm64"
            );
        }
    }
    Ok(())
}

pub(super) fn preflight(root: &Path) -> Result<()> {
    preflight_version(root, &PythonVersion::new(3, 12, 13))
}

/// 原生库重定位与依赖封闭性检查：
/// 在 macOS 上逐映像修正 install name 并重新代码签名；
/// 在 Linux 上校验 ELF DT_NEEDED 闭包并配置 rpath；
/// 在 Windows 上校验 PE 导入表，拒绝任何未经授权的外部依赖。
pub(super) fn relocate(output: &Path) -> Result<()> {
    relocate_with_components(output, &[]).map(|_| ())
}

pub(super) fn check_architecture(path: &Path, rid: &str) -> Result<()> {
    platform_abi::check_architecture(path, rid)
}

pub(super) fn relocate_with_components(
    output: &Path,
    aliases: &[super::components::Alias],
) -> Result<serde_json::Value> {
    let platform = PlatformKind::current()?;
    let shim = platform.shim_name();
    let sys_deps = platform.system_dependencies();

    match platform {
        PlatformKind::MacOSArm64 => {
            return platform_relocate::relocate_macos_with_components(
                output, shim, sys_deps, aliases,
            );
        }
        PlatformKind::LinuxX64 => {
            platform_relocate::relocate_linux(output, shim, sys_deps)?;
        }
        PlatformKind::WindowsX64 => {
            platform_relocate::relocate_windows(output, shim, sys_deps)?;
        }
    }
    Ok(serde_json::json!({"schema":1,"policy":"not_applicable","files":[]}))
}

/// patchlevel.h 的 PY_VERSION 必须逐段完全匹配选中解释器。
pub(super) fn header_matches(header: &str, version: &PythonVersion) -> bool {
    let expected = format!("\"{}\"", version.version_str());
    header.lines().any(|line| {
        line.split_whitespace().collect::<Vec<_>>() == ["#define", "PY_VERSION", expected.as_str()]
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_requires_exact_micro_and_directive() {
        let version = PythonVersion::new(3, 12, 13);
        assert!(header_matches("#define PY_VERSION \"3.12.13\"", &version));
        assert!(!header_matches("#define PY_VERSION \"3.12.14\"", &version));
        assert!(!header_matches(
            "/* 3.12.13 */\n#define PY_VERSION \"3.12.13rc1\"",
            &version
        ));
    }

    #[test]
    fn test_platform_consistency() {
        let current = PlatformKind::current().unwrap();
        assert_eq!(current.rid(), rid().unwrap());
        assert_eq!(current.shim_name(), shim_name());
        assert_eq!(current.library_name(), library_name());
    }

    #[test]
    fn windows_restart_manager_and_cng_require_exact_system_names() {
        let deps = PlatformKind::WindowsX64.system_dependencies();
        let allowed = |name| platform_relocate::windows_system_import(name, deps);
        assert!(allowed("RstrtMgr.DLL"));
        assert!(allowed("bcryptprimitives.DLL"));
        assert!(allowed("API-MS-WIN-CRT-HEAP-L1-1-0.DLL"));
        for name in [
            "Rstrtmgr.dll.bak",
            "Rstrtmgr-helper.dll",
            r"vendor\Rstrtmgr.dll",
            "bcryptprimitives.dll.bak",
            "bcryptprimitives-helper.dll",
            r"vendor\bcryptprimitives.dll",
            "MSVCP140.dll",
            "VCRUNTIME140.dll",
        ] {
            assert!(!allowed(name), "{name}");
        }
    }

    #[test]
    fn windows_psapi_only_allows_system_basename() {
        let deps = PlatformKind::WindowsX64.system_dependencies();
        assert!(platform_relocate::windows_system_import("PsApi.DLL", deps));
        for name in [
            "PSAPI-helper.dll",
            "PSAPI.dll.bak",
            r"vendor\PSAPI.dll",
            "C:/Windows/System32/PSAPI.dll",
        ] {
            assert!(
                !platform_relocate::windows_system_import(name, deps),
                "{name}"
            );
        }
        // 以同名 shim 作为载荷输入，必须在尝试加载或读取 PE 前拒绝。
        let error =
            platform_relocate::relocate_windows(Path::new("absent-psapi-input"), "pSaPi.DLL", deps)
                .unwrap_err();
        assert!(error.to_string().contains("PSAPI.dll 不允许随包同名副本"));
    }

    #[test]
    fn windows_device_and_symbol_system_names_are_exact() {
        let deps = PlatformKind::WindowsX64.system_dependencies();
        let allowed = |name: &str| platform_relocate::windows_system_import(name, deps);
        for name in ["DbgHelp.DLL", "SetupApi.dll", "dXgi.dLl"] {
            assert!(allowed(name));
            for variant in [
                format!("x{name}"),
                format!("{name}.old"),
                format!(r"vendor\{name}"),
                format!("C:/Windows/System32/{name}"),
            ] {
                assert!(!allowed(&variant), "{variant}");
            }
            let error = platform_relocate::relocate_windows(Path::new("absent-pe"), name, deps)
                .unwrap_err();
            assert!(error.to_string().contains("不允许随包同名副本"));
        }
        for crt in ["MSVCP140.dll", "MSVCP140_1.dll", "VCRUNTIME140_1.dll"] {
            assert!(!allowed(crt), "{crt}");
        }
    }

    #[test]
    fn windows_reserved_payload_cannot_hide_as_empty_data() {
        let root = std::env::temp_dir().join(format!("ryupy-reserved-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        for name in [
            "PsApi.DLL",
            "DbgHelp.DLL",
            "SetupApi.dll",
            "dXgi.dLl",
            "DXGI.DLL.bak",
        ] {
            let path = root.join(name);
            std::fs::write(&path, []).unwrap();
            let found = platform_relocate::is_native_image_for_rid(&path, "win-x64");
            std::fs::remove_file(&path).unwrap();
            assert_eq!(found, !name.ends_with(".bak"), "{name}");
        }
        std::fs::remove_dir(root).unwrap();
    }

    #[test]
    fn test_all_platforms_metadata() {
        for rid_str in ["osx-arm64", "linux-x64", "win-x64"] {
            let p = PlatformKind::from_rid(rid_str).unwrap();
            assert_eq!(p.rid(), rid_str);
            assert!(!p.target_triple().is_empty());
            assert!(!p.archive_url().is_empty());
            assert!(!p.search_paths().is_empty());
            assert!(!p.extension_suffixes().is_empty());
            assert!(!p.system_dependencies().is_empty());
            let policy = p.certificate_policy();
            assert_eq!(policy["mode"], "system_default");
        }
        assert!(PlatformKind::WindowsX64.copy_directories().contains(&"tcl"));
        assert!(PlatformKind::MacOSArm64.copy_directories().contains(&"lib"));
        assert!(PlatformKind::LinuxX64.copy_directories().contains(&"lib"));
    }
}

// 真实目标RID门只在本模块注册；跨RID的独立源码include保持纯结构覆盖。
#[cfg(all(test, target_os = "macos"))]
#[path = "cpython_macho_relocation_production_tests.rs"]
mod macho_relocation_production_tests;
