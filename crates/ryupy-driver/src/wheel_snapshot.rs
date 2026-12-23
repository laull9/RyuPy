//! opt-in 固定纯 wheel 快照：用户锁定 archive + 明示资源根，不能从 RECORD 自行获得授权。
use crate::{
    aot_layout::OwnedAttempt,
    modules::{SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use rustix::{
    fd::OwnedFd,
    fs::{self, AtFlags, Mode, OFlags},
};
use serde::Deserialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{File, Metadata, OpenOptions},
    io::{Read, Write},
    os::unix::fs::MetadataExt,
    path::{Component, Path, PathBuf},
};
#[path = "wheel_snapshot_archive.rs"]
mod archive;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Lock {
    schema_version: u32,
    wheel: PathBuf,
    sha256: String,
    packages: Vec<Package>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Package {
    anchor: String,
    roots: Vec<String>,
}
pub(crate) struct Plan {
    root: PathBuf,
    top: String,
    hash: String,
    bytes: BTreeMap<String, Vec<u8>>,
    selections: Vec<(String, Vec<String>)>,
}
fn absolute(path: &Path) -> Result<PathBuf> {
    let p = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()?.join(path)
    };
    let mut out = PathBuf::from("/");
    for part in p.components() {
        match part {
            Component::RootDir | Component::CurDir => {}
            Component::Normal(name) => out.push(name),
            _ => anyhow::bail!("wheel 输入不接受父级或别名路径"),
        }
    }
    ensure!(
        out.is_absolute() && out.file_name().is_some(),
        "wheel 输入须为具体文件"
    );
    Ok(out)
}
fn open_dir(start: &OwnedFd, path: &std::ffi::OsStr) -> Result<OwnedFd> {
    Ok(fs::openat(
        start,
        path,
        OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?)
}
/// 持有逐层真实父目录句柄，不追随中间/末端符号链接；打开后才确定普通文件。
pub(crate) fn open_regular(path: &Path) -> Result<File> {
    let p = absolute(path)?;
    let mut ancestors = vec![fs::open(
        "/",
        OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?];
    let parent = p.parent().context("wheel 输入缺父级")?;
    for part in parent.components() {
        if let Component::Normal(name) = part {
            let next = open_dir(ancestors.last().context("空父链")?, name)?;
            ancestors.push(next);
        }
    }
    let dir = ancestors.last().context("空父链")?;
    let leaf = p.file_name().context("wheel 输入缺文件名")?;
    let before = fs::statat(dir, leaf, AtFlags::SYMLINK_NOFOLLOW)?;
    ensure!(
        fs::FileType::from_raw_mode(before.st_mode) == fs::FileType::RegularFile
            && before.st_nlink == 1,
        "wheel 输入须为独占普通文件"
    );
    let file = File::from(fs::openat(
        dir,
        leaf,
        OFlags::RDONLY | OFlags::NONBLOCK | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?);
    let after = file.metadata()?;
    ensure!(
        after.is_file()
            && after.nlink() == 1
            && after.dev() == before.st_dev
            && after.ino() == before.st_ino,
        "wheel 输入身份变化"
    );
    Ok(file)
}
fn stable(a: &Metadata, b: &Metadata) -> bool {
    a.dev() == b.dev()
        && a.ino() == b.ino()
        && a.len() == b.len()
        && a.nlink() == b.nlink()
        && a.mtime() == b.mtime()
        && a.mtime_nsec() == b.mtime_nsec()
        && a.ctime() == b.ctime()
        && a.ctime_nsec() == b.ctime_nsec()
}
fn read_snapshot(path: &Path, limit: usize) -> Result<Vec<u8>> {
    let file = open_regular(path)?;
    let before = file.metadata()?;
    ensure!(before.len() <= limit as u64, "wheel 输入超过上限");
    let mut bytes = Vec::new();
    (&file).take(limit as u64 + 1).read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 == before.len()
            && stable(&before, &file.metadata()?)
            && stable(&before, &open_regular(path)?.metadata()?),
        "wheel 输入读取期间变化"
    );
    Ok(bytes)
}
fn ordinary_name(name: &str) -> bool {
    name.split('.').all(|p| {
        let mut b = p.bytes();
        b.next()
            .is_some_and(|x| x.is_ascii_alphabetic() || x == b'_')
            && b.all(|x| x.is_ascii_alphanumeric() || x == b'_')
    }) && !name.is_empty()
        && name.split('.').next() != Some("__main__")
}
fn source_path(name: &str, kind: SourceKind) -> Result<String> {
    let base = name.replace('.', "/");
    match kind {
        SourceKind::Package => Ok(format!("{base}/__init__.py")),
        SourceKind::ModuleFile => Ok(format!("{base}.py")),
        _ => anyhow::bail!("wheel 不能声明入口模块"),
    }
}
pub(crate) fn create_private_root(attempt: &Path) -> Result<(PathBuf, OwnedFd)> {
    let p = absolute(attempt)?;
    let mut dirs = vec![fs::open(
        "/",
        OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC,
        Mode::empty(),
    )?];
    for part in p.components() {
        if let Component::Normal(name) = part {
            dirs.push(open_dir(dirs.last().context("空父链")?, name)?);
        }
    }
    let parent = dirs.last().context("空 attempt 父链")?;
    fs::mkdirat(
        parent,
        "ryupy-wheel-0",
        Mode::RUSR | Mode::WUSR | Mode::XUSR,
    )?;
    let fd = open_dir(parent, std::ffi::OsStr::new("ryupy-wheel-0"))?;
    ensure!(
        fs::fstat(&fd)?.st_mode & 0o077 == 0,
        "wheel 快照目录必须私有"
    );
    Ok((p.join("ryupy-wheel-0"), fd))
}
pub(crate) fn prepare(lock_path: &Path, owned: &OwnedAttempt, attempt: &Path) -> Result<Plan> {
    let lock_path = absolute(lock_path)?;
    let lock: Lock = serde_json::from_slice(&read_snapshot(&lock_path, 1024 * 1024)?)?;
    ensure!(
        lock.schema_version == 1
            && (1..=256).contains(&lock.packages.len())
            && lock.sha256.len() == 64
            && lock
                .sha256
                .bytes()
                .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f')),
        "wheel lock 版本/摘要/声明数不符"
    );
    let wheel = if lock.wheel.is_absolute() {
        lock.wheel
    } else {
        lock_path
            .parent()
            .context("wheel lock 缺父级")?
            .join(lock.wheel)
    };
    ensure!(
        wheel.extension().is_some_and(|x| x == "whl"),
        "必须显式选择 .whl"
    );
    let raw = read_snapshot(&wheel, archive::ARCHIVE_MAX)?;
    let all = archive::inspect(&raw, &lock.sha256)?;
    let top = lock.packages[0]
        .anchor
        .split('.')
        .next()
        .context("缺首个包")?
        .to_owned();
    ensure!(
        ordinary_name(&top) && all.contains_key(&format!("{top}/__init__.py")),
        "仅支持普通硬顶级包"
    );
    let record = all
        .keys()
        .find(|n| n.ends_with(".dist-info/RECORD") && n.matches('/').count() == 1)
        .context("缺分发根")?;
    let meta = record.split('/').next().context("缺分发根")?;
    ensure!(
        all.keys()
            .all(|n| n.starts_with(&format!("{top}/")) || n.starts_with(&format!("{meta}/"))),
        "仅支持单独顶级包，不接受其它 wheel 安装根"
    );
    let mut bytes = BTreeMap::new();
    // 所有可编译 package .py 仅来自同一审核 archive；不导出其它数据或分发元数据。
    for (p, b) in all
        .iter()
        .filter(|(p, _)| p.starts_with(&format!("{top}/")) && p.ends_with(".py"))
    {
        bytes.insert(p.clone(), b.clone());
    }
    let mut roots = BTreeSet::<String>::new();
    let mut anchors = BTreeSet::<String>::new();
    let mut resource_count = 0;
    let mut total = 0u64;
    let mut selections = Vec::new();
    for package in lock.packages {
        let anchor = package.anchor;
        ensure!(
            ordinary_name(&anchor)
                && anchor.split('.').next() == Some(top.as_str())
                && anchors.insert(anchor.clone()),
            "wheel anchor 无效/重复"
        );
        let prefix = format!("{}/", anchor.replace('.', "/"));
        ensure!(
            bytes.contains_key(&format!("{prefix}__init__.py"))
                && !package.roots.is_empty()
                && package.roots.len() <= 256,
            "wheel anchor 或资源根无效"
        );
        let mut selected = Vec::<String>::new();
        for requested in package.roots {
            if requested != "." {
                crate::resources::validate_layout_artifact_path(&requested)?;
            }
            let subroot = if requested == "." {
                prefix.clone()
            } else {
                format!("{prefix}{requested}/")
            };
            ensure!(
                !roots
                    .iter()
                    .any(|r| r.starts_with(&subroot) || subroot.starts_with(r))
                    && roots.insert(subroot.clone()),
                "wheel 资源根重叠/重复"
            );
            let prior = selected.len();
            for (p, b) in all.iter().filter(|(p, _)| p.starts_with(&subroot)) {
                // Python 源码、类型声明不是数据；不按项目名或数据扩展名挑选。
                let lower = p.to_ascii_lowercase();
                if lower.ends_with(".py") || lower.ends_with(".pyi") {
                    continue;
                }
                let rel = p.strip_prefix(&prefix).context("资源不在 anchor 下")?;
                crate::resources::validate_layout_artifact_path(rel)?;
                ensure!(
                    bytes.insert(p.clone(), b.clone()).is_none(),
                    "资源与已有数据/源码冲突"
                );
                selected.push(rel.to_owned());
                resource_count += 1;
                total = total.checked_add(b.len() as u64).context("资源总量溢出")?;
                ensure!(
                    resource_count <= 1024
                        && total <= 64 * 1024 * 1024
                        && b.len() <= 16 * 1024 * 1024,
                    "资源限额"
                );
            }
            ensure!(selected.len() > prior, "明示 wheel 资源根无有效数据");
        }
        selected.sort();
        selections.push((anchor, selected));
    }
    let (root, root_fd) = owned.create_private_wheel_root(attempt)?;
    let mut dirs = BTreeMap::from([(String::new(), root_fd)]);
    for (rel, b) in &bytes {
        let mut parts: Vec<_> = rel.split('/').collect();
        let leaf = parts.pop().context("空快照文件名")?;
        let mut parent = String::new();
        for part in parts {
            let next = if parent.is_empty() {
                part.to_owned()
            } else {
                format!("{parent}/{part}")
            };
            if !dirs.contains_key(&next) {
                let dir = dirs.get(&parent).context("快照父级丢失")?;
                fs::mkdirat(dir, part, Mode::RUSR | Mode::WUSR | Mode::XUSR)?;
                let child = open_dir(dir, std::ffi::OsStr::new(part))?;
                dirs.insert(next.clone(), child);
            }
            parent = next;
        }
        let dir = dirs.get(&parent).context("快照父级丢失")?;
        let fd = fs::openat(
            dir,
            leaf,
            OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL | OFlags::NOFOLLOW | OFlags::CLOEXEC,
            Mode::RUSR | Mode::WUSR,
        )?;
        let mut file = File::from(fd);
        file.write_all(b)?;
        file.sync_all()?;
    }
    Ok(Plan {
        root,
        top,
        hash: lock.sha256,
        bytes,
        selections,
    })
}
impl Plan {
    pub(crate) fn root(&self) -> &Path {
        &self.root
    }
    pub(crate) fn anchors(&self) -> Vec<String> {
        self.selections.iter().map(|(a, _)| a.clone()).collect()
    }
    pub(crate) fn selections(&self) -> &[(String, Vec<String>)] {
        &self.selections
    }
    pub(crate) fn source_text(
        &self,
        name: &str,
        path: &Path,
        kind: SourceKind,
    ) -> Result<Option<String>> {
        let absolute = absolute(path)?;
        if name.split('.').next() != Some(self.top.as_str()) {
            ensure!(
                !absolute.starts_with(&self.root),
                "未授权模块使用 wheel 快照根"
            );
            return Ok(None);
        }
        let rel = source_path(name, kind)?;
        ensure!(
            absolute == self.root.join(&rel),
            "wheel 源码被其他搜索根遮蔽"
        );
        let bytes = self.bytes.get(&rel).context("wheel 源码不在审核快照")?;
        Ok(Some(String::from_utf8(bytes.clone())?))
    }
    pub(crate) fn validate_sources(&self, sources: &[SourceModule]) -> Result<()> {
        for source in sources {
            if let Some(expected) =
                self.source_text(&source.name, &source.resolved_source_path, source.kind)?
            {
                ensure!(
                    source.hard && !source.candidate && expected == source.text,
                    "wheel 编译源码不是审核硬源码"
                );
            }
        }
        for (anchor, _) in &self.selections {
            ensure!(
                sources
                    .iter()
                    .any(|s| s.name == *anchor && s.kind == SourceKind::Package && s.hard),
                "wheel anchor 未进入真实源码图"
            );
        }
        Ok(())
    }
    pub(crate) fn resource_hashes(&self) -> Result<BTreeMap<PathBuf, String>> {
        let mut result = BTreeMap::new();
        for (anchor, files) in &self.selections {
            for file in files {
                let rel = format!("{}/{file}", anchor.replace('.', "/"));
                let hash = archive::sha256(self.bytes.get(&rel).context("资源没有审核字节")?);
                ensure!(
                    result.insert(self.root.join(rel), hash).is_none(),
                    "重复资源路径"
                );
            }
        }
        Ok(result)
    }
    pub(crate) fn write_report(&self, out: &Path) -> Result<()> {
        let report = serde_json::json!({"schema_version":1,"wheel_sha256":self.hash,"top_level":self.top,
            "resource_anchors":self.selections,"source_authority":"locked_archive_bytes","format":"strict-pure-wheel-zip32"});
        let mut file = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(out.join("wheel-resource-snapshot.json"))?;
        file.write_all(&serde_json::to_vec_pretty(&report)?)?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn resolved_source_must_match_audited_name_path_and_bytes() {
        let temp = std::env::current_dir().unwrap().join("known-wheel");
        let plan = Plan {
            root: temp.clone(),
            top: "pkg".into(),
            hash: "0".repeat(64),
            bytes: BTreeMap::from([("pkg/__init__.py".into(), b"pass\n".to_vec())]),
            selections: vec![],
        };
        assert_eq!(
            plan.source_text("pkg", &temp.join("pkg/__init__.py"), SourceKind::Package)
                .unwrap()
                .as_deref(),
            Some("pass\n")
        );
        assert!(
            plan.source_text("pkg", &temp.join("other/__init__.py"), SourceKind::Package)
                .is_err()
        );
        assert!(
            plan.source_text("other", &temp.join("pkg/__init__.py"), SourceKind::Package)
                .is_err()
        );
        assert!(
            plan.source_text(
                "pkg.missing",
                &temp.join("pkg/missing.py"),
                SourceKind::ModuleFile
            )
            .is_err()
        );
    }
}
