//! 可选 Linux x64 PBS 调试节裁剪。仅处理本次独占部署树中的 libpython 对；
//! 在 patchelf 重定位前校验加载映像，缓存、稳定 ABI 库和扩展不交给 objcopy。
use super::{Plan, native};
use anyhow::{Context, Result, bail, ensure};
use serde_json::{Value, json};
use std::{ffi::OsStr, fs, io::Read, path::Path, process::Command};

#[path = "cpython_elf_equivalence.rs"]
mod elf;

const OPTION: &str = "RYUPY_CPYTHON_STRIP_DEBUG";
const RELEASES: &str = "https://github.com/astral-sh/python-build-standalone/releases";
const TARGET: &str = "x86_64-unknown-linux-gnu";

fn enabled(value: Option<&OsStr>) -> Result<bool> {
    match value {
        None => Ok(false),
        Some(v) if v == "0" => Ok(false),
        Some(v) if v == "1" => Ok(true),
        _ => bail!("{OPTION} 只接受 0 或 1"),
    }
}

pub(super) fn apply(plan: &Plan, python: &Path, requested: bool) -> Result<Option<Value>> {
    let value = std::env::var_os(OPTION);
    if requested {
        ensure!(
            value.is_none(),
            "--strip-libpython-debug 与已设置的 {OPTION} 互斥"
        );
        return prepare(plan, python)
            .context("--strip-libpython-debug：拒绝裁剪 libpython")
            .map(Some);
    }
    if !enabled(value.as_deref())? {
        return Ok(None);
    }
    prepare(plan, python)
        .with_context(|| format!("{OPTION}=1：拒绝裁剪 libpython"))
        .map(Some)
}

/// 与自动下载器使用相同的精确来源约束；来源记录本身不是二进制身份凭证。
fn authorize(
    version: &str,
    project: &str,
    build: &str,
    url: &str,
    origin: &Value,
    meta: &Value,
) -> Result<()> {
    let prefix = format!("{RELEASES}/download/{build}/cpython-{version}+{build}-{TARGET}");
    let archive = |key: &str, suffix: &str| {
        origin[key].as_str().is_some_and(|s| {
            s.replace("%2B", "+").replace("%2b", "+") == format!("{prefix}-{suffix}")
        })
    };
    ensure!(
        project == "python-build-standalone"
            && origin["project"] == project
            && build.len() == 8
            && build.bytes().all(|b| b.is_ascii_digit())
            && url == format!("{RELEASES}/tag/{build}")
            && origin["release"] == url
            && archive("install_archive", "install_only.tar.gz")
            && archive("metadata_archive", "pgo+lto-full.tar.zst")
            && meta["python_version"] == version
            && meta["target_triple"] == TARGET
            && meta["libpython_link_mode"] == "shared",
        "仅支持来源、版本和目标匹配的官方 PBS Linux x64 共享发行"
    );
    Ok(())
}

// 比较完整副本而非只检查同名、大小或动态符号。内存与发行包大小无关。
fn identical(left: &Path, right: &Path) -> Result<u64> {
    let mut a = fs::File::open(left)?;
    let mut b = fs::File::open(right)?;
    let size = a.metadata()?.len();
    ensure!(
        size > 0 && size <= 1 << 30 && size == b.metadata()?.len(),
        "libpython 副本大小不匹配或超限"
    );
    let mut x = [0; 32768];
    let mut y = [0; 32768];
    let mut rest = size as usize;
    while rest > 0 {
        let n = rest.min(x.len());
        a.read_exact(&mut x[..n])?;
        b.read_exact(&mut y[..n])?;
        ensure!(x[..n] == y[..n], "libpython 副本内容不同");
        rest -= n;
    }
    Ok(size)
}

fn check_name(path: &Path, expected: &str) -> Result<()> {
    let result = Command::new("patchelf")
        .arg("--print-soname")
        .arg(path)
        .output()
        .context("无法读取 libpython DT_SONAME")?;
    ensure!(
        result.status.success() && result.stdout == format!("{expected}\n").as_bytes(),
        "libpython DT_SONAME 与预期 {expected} 不匹配"
    );
    Ok(())
}

fn prepare(plan: &Plan, python: &Path) -> Result<Value> {
    ensure!(native::rid()? == "linux-x64", "仅支持 Linux x64");
    let origin: Value = serde_json::from_slice(
        &fs::read(python.join("distribution-source.json"))
            .context("缺少 PBS distribution-source.json")?,
    )?;
    let meta: Value = serde_json::from_slice(
        &fs::read(python.join("PYTHON.json")).context("缺少 PBS PYTHON.json")?,
    )?;
    authorize(
        &plan.version.version_str(),
        &plan.source.project,
        &plan.source.build_id,
        &plan.source.source_url,
        &origin,
        &meta,
    )?;
    let alias = format!("libpython{}.{}.so", plan.version.major, plan.version.minor);
    let name = format!("{alias}.1.0");
    let source = plan.root.join("lib");
    let lib = python.join("lib");
    ensure!(
        source.canonicalize()? == plan.root.canonicalize()?.join("lib")
            && lib.canonicalize()? == python.canonicalize()?.join("lib")
            && !lib.canonicalize()?.starts_with(plan.root.canonicalize()?),
        "libpython 裁剪目录越界"
    );
    transform(&source, &lib, &name, &alias)
}

/// 源侧必须具有真实链接关系；部署已解引用，两个路径必须是独立普通副本。
fn transform(source: &Path, lib: &Path, name: &str, alias: &str) -> Result<Value> {
    let original = source.join(name);
    let link = source.join(alias);
    let main = lib.join(name);
    let other = lib.join(alias);
    ensure!(
        original.symlink_metadata()?.is_file()
            && link.is_symlink()
            && link.canonicalize()? == original.canonicalize()?,
        "PBS libpython 别名未指向实际 SONAME"
    );
    for path in [&main, &other] {
        let info = path.symlink_metadata()?;
        ensure!(info.is_file(), "libpython 部署目标不是普通文件");
        #[cfg(unix)]
        {
            use std::os::unix::fs::MetadataExt;
            ensure!(info.nlink() == 1, "libpython 部署目标存在硬链接");
        }
    }
    let before = identical(&original, &main)?;
    identical(&main, &other)?;
    check_name(&main, name)?;
    // 两份输出均先在隔离子目录准备；只有校验全部完成后才允许替换。
    let scratch = lib.join(".ryupy-strip-debug");
    fs::create_dir(&scratch)?;
    let result = (|| -> Result<Value> {
        let candidate = scratch.join(name);
        let second = scratch.join(alias);
        let status = Command::new("objcopy")
            .arg("--strip-debug")
            .arg(&main)
            .arg(&candidate)
            .status()
            .context("无法启动 objcopy --strip-debug")?;
        ensure!(status.success(), "objcopy --strip-debug 失败：{status}");
        let info = candidate.symlink_metadata()?;
        ensure!(
            info.is_file() && info.len() < before,
            "objcopy 未生成更小的普通文件"
        );
        elf::verify(&main, &candidate)?;
        check_name(&candidate, name)?;
        fs::copy(&candidate, &second)?;
        let after = identical(&candidate, &second)?;
        fs::set_permissions(&candidate, main.metadata()?.permissions())?;
        fs::set_permissions(&second, other.metadata()?.permissions())?;

        // 第二次 rename 失败时退回原副本；外层部署事务也会拒绝发布。
        let backup = scratch.join("original");
        fs::rename(&main, &backup)?;
        if let Err(err) = fs::rename(&candidate, &main).and_then(|_| fs::rename(&second, &other)) {
            fs::rename(&backup, &main).context("恢复原 libpython 失败")?;
            return Err(err.into());
        }
        Ok(json!({
            "schema": 1, "phase": "before_native_relocation", "tool": "objcopy --strip-debug",
            "soname": name, "paths": [format!("python/lib/{name}"), format!("python/lib/{alias}")],
            "bytes_per_file_before": before, "bytes_per_file_after": after,
            "source_and_staged_copies_identical": true,
            "elf_verification": "elf64_le_x86_64_phdr_dynamic_pt_load_except_e_shoff_e_shnum_e_shstrndx"
        }))
    })();
    fs::remove_dir_all(scratch).context("清理 libpython 裁剪目录失败")?;
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn explicit_switch_only() {
        assert!(!enabled(None).unwrap());
        assert!(!enabled(Some(OsStr::new("0"))).unwrap());
        assert!(enabled(Some(OsStr::new("1"))).unwrap());
        assert!(enabled(Some(OsStr::new("true"))).is_err());
    }

    #[test]
    fn frozen_release_must_match() {
        let url = format!("{RELEASES}/tag/20250529");
        let stem = format!("{RELEASES}/download/20250529/cpython-3.13.3%2B20250529-{TARGET}");
        let origin = json!({
            "project": "python-build-standalone", "release":url,
            "install_archive": format!("{stem}-install_only.tar.gz"),
            "metadata_archive": format!("{stem}-pgo%2Blto-full.tar.zst")
        });
        let meta = json!({"python_version":"3.13.3","target_triple":TARGET,"libpython_link_mode":"shared"});
        let test = |o: &Value, m: &Value| {
            authorize("3.13.3", "python-build-standalone", "20250529", &url, o, m)
        };
        test(&origin, &meta).unwrap();
        for key in ["project", "release", "install_archive", "metadata_archive"] {
            let mut bad = origin.clone();
            bad[key] = json!("wrong");
            assert!(test(&bad, &meta).is_err());
        }
        for key in ["python_version", "target_triple", "libpython_link_mode"] {
            let mut bad = meta.clone();
            bad[key] = json!("wrong");
            assert!(test(&origin, &bad).is_err());
        }
    }
}
