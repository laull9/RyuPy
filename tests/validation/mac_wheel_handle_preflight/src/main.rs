//! macOS arm64 与现 Linux wheel nofollow 合同的独立普通文件 preflight（非产品）。
use anyhow::{Context,Result,ensure};
use rustix::{fd::OwnedFd,fs::{self,AtFlags,Mode,OFlags}};
use std::{fs::{File,Metadata},io::{Read,Write},os::unix::fs::{MetadataExt,symlink},path::{Component,Path,PathBuf}};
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
            && after.dev() == before.st_dev as u64
            && after.ino() == before.st_ino as u64,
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

struct Scratch(PathBuf);
impl Drop for Scratch { fn drop(&mut self) { let _=std::fs::remove_dir_all(&self.0); } }
fn bytes(mut file:File)->Result<Vec<u8>>{let mut out=Vec::new();file.read_to_end(&mut out)?;Ok(out)}
fn main()->Result<()>{
    ensure!(std::env::consts::OS=="macos" && std::env::consts::ARCH=="aarch64","wrong actual host");
    let scratch=std::env::temp_dir().canonicalize()?.join(format!("ryu-mac-wheel-{}",std::process::id()));
    std::fs::create_dir(&scratch)?;let scratch=Scratch(scratch);let root=&scratch.0;
    let ordinary=root.join("ordinary");std::fs::create_dir(&ordinary)?;
    let leaf=ordinary.join("resource.whl");std::fs::write(&leaf,b"original")?;
    ensure!(read_snapshot(&leaf,1024)?==b"original","ordinary file mismatch");
    let alias=root.join("ordinary-link");symlink(&ordinary,&alias)?;
    ensure!(read_snapshot(&alias.join("resource.whl"),1024).is_err(),"parent symlink accepted");
    let link=root.join("resource-link.whl");symlink(&leaf,&link)?;
    ensure!(read_snapshot(&link,1024).is_err(),"leaf symlink accepted");
    let hard=root.join("resource-hard.whl");std::fs::hard_link(&leaf,&hard)?;
    ensure!(read_snapshot(&leaf,1024).is_err() && read_snapshot(&hard,1024).is_err(),"hardlink accepted");
    std::fs::remove_file(&hard)?;
    ensure!(read_snapshot(&ordinary,1024).is_err(),"directory read as file");
    ensure!(read_snapshot(&leaf,1024)?==b"original","negative touched original");
    println!("MAC_NOFOLLOW ordinary=true parent_symlink_rejected=true leaf_symlink_rejected=true hardlink_rejected=true directory_rejected=true");
    let root_fd=fs::open(root,OFlags::RDONLY|OFlags::DIRECTORY|OFlags::NOFOLLOW|OFlags::CLOEXEC,Mode::empty())?;
    let held=open_dir(&root_fd,std::ffi::OsStr::new("ordinary"))?;
    let opened=open_regular(&leaf)?;
    let initial=opened.metadata()?;
    std::fs::rename(&ordinary,root.join("renamed"))?;
    std::fs::create_dir(&ordinary)?;std::fs::write(&leaf,b"changed!")?;
    let old_relative=File::from(fs::openat(&held,"resource.whl",OFlags::RDONLY|OFlags::NOFOLLOW|OFlags::CLOEXEC,Mode::empty())?);
    let current=open_regular(&leaf)?;
    ensure!(stable(&initial,&old_relative.metadata()?) && !stable(&initial,&current.metadata()?),"held identity mismatch");
    ensure!(bytes(opened)?==b"original" && bytes(old_relative)?==b"original" && bytes(current)?==b"changed!","held path mismatch");
    println!("MAC_HELD_DIRECTORY pinned_read=original new_lexical=changed identity_not_equal=true");
    let (private,fd)=create_private_root(root)?;
    let generated=fs::openat(&fd,"selected-data",OFlags::WRONLY|OFlags::CREATE|OFlags::EXCL|OFlags::NOFOLLOW|OFlags::CLOEXEC,Mode::RUSR|Mode::WUSR)?;
    let mut file=File::from(generated);file.write_all(b"approved")?;file.sync_all()?;drop(file);
    ensure!(fs::openat(&fd,"selected-data",OFlags::WRONLY|OFlags::CREATE|OFlags::EXCL|OFlags::NOFOLLOW|OFlags::CLOEXEC,Mode::RUSR|Mode::WUSR).is_err(),"exclusive name reaccepted");
    ensure!(read_snapshot(&private.join("selected-data"),1024)?==b"approved","private file changed");
    println!("MAC_PRIVATE_STAGE permissions_0700=true exclusive_create=true data_exact=true");
    Ok(())
}
