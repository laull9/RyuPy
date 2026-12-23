//! 仅在已签入本轮的临时试验树运行。通过原版低层 driver 发布同一批已审计 PE。
use anyhow::{Context, Result, ensure};
use std::fs;
use std::path::{Path, PathBuf};

fn exact(path: &Path) -> Result<Vec<u8>> {
    let stat = fs::symlink_metadata(path)?;
    ensure!(stat.is_file() && stat.len() > 0 && path == path.canonicalize()?);
    Ok(fs::read(path)?)
}

#[test]
fn publish_verified_pe_images() -> Result<()> {
    let temp = PathBuf::from(std::env::var_os("RUNNER_TEMP").context("缺少隔离目录")?);
    ensure!(temp.is_absolute() && temp == temp.canonicalize()?);
    let moved = temp.join("移动 有序 PE");
    let stage = temp.join("ordered-native-input");
    for case in ["ordinary", "positive", "repeat", "absent", "hook"] {
        let root = stage.join(case);
        let name = format!("{case}.dll");
        let program = root.join(&name);
        let runtime = root.join("RyuPy.Runtime.dll");
        let bytes = exact(&moved.join(&name))?;
        let original = exact(&moved.join("RyuPy.Runtime.dll"))?;
        ensure!(exact(&program)? == bytes && exact(&runtime)? == original);
        ensure!(fs::read_dir(&root)?.count() == 4);
        for part in ["RuntimeDependencies.props", "ThirdPartyNotices.sqlite3.txt"] {
            exact(&root.join(part))?;
        }

        // 真实 SDK、ILC、入口布局校验与 canonicalize。不走手写 Host 或自定义链接器。
        let exe = crate::aot::publish(&program, &root).with_context(|| format!("发布 {case}"))?;
        ensure!(exact(&program)? == bytes && exact(&runtime)? == original);
        let product = exe.parent().context("无发布目录")?;
        let work = product.parent().context("无本轮 host")?;
        ensure!(work.parent() == Some(root.as_path()) && product == work.join("publish"));
        ensure!(exact(&work.join("host/Program.cs"))? == crate::aot::HOST_PROGRAM.as_bytes());
        ensure!(exact(&exe)?.starts_with(b"\x7fELF\x02\x01\x01"));
        fs::write(root.join("entry.txt"), exe.file_name().context("缺入口文件名")?.as_encoded_bytes())?;
    }
    Ok(())
}
