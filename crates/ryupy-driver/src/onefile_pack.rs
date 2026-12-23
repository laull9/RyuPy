//! 构建机通过有界管道压缩 RYUPYOF1，避免在暂存目录写入、再读回一份完整明文归档。
//! SDK 构建日志与压缩进程日志分开；失败只保留诊断，不发布或复用部分压缩结果。
use super::{Compression, archive, sdk};
use anyhow::{Context, Result, ensure};
use std::fs::File;
use std::io::{BufWriter, ErrorKind, Write};
use std::path::Path;
use std::process::{Command, Stdio};

pub(super) fn prepare(root: &Path) -> Result<()> {
    sdk(
        root,
        "pack-build",
        &["build", "Pack.csproj", "-c", "Release", "-o", "pack-tool"],
    )
}

pub(super) fn archive_to_compressor(
    root: &Path,
    dist: &Path,
    executable: &Path,
    compression: Compression,
) -> Result<()> {
    compress(root, compression, |out| {
        archive::write_to(dist, executable, out)
    })
}

fn compress(
    root: &Path,
    compression: Compression,
    produce: impl FnOnce(&mut dyn Write) -> Result<()>,
) -> Result<()> {
    // 不让 SDK 充当 stdin 中转。stdout/stderr 直接写日志，不会在发送大树时因管道满而互等。
    let mut child = Command::new(crate::dotnet::dotnet_exe())
        .arg(root.join("pack-tool/Pack.dll"))
        .args(compression.pack_args())
        .current_dir(root)
        .stdin(Stdio::piped())
        .stdout(File::create(root.join("pack.stdout.log"))?)
        .stderr(File::create(root.join("pack.stderr.log"))?)
        .spawn()
        .context("无法启动 onefile 归档压缩器")?;
    let result = (|| -> Result<()> {
        let stdin = child.stdin.take().context("压缩器缺少标准输入管道")?;
        let mut out = BufWriter::with_capacity(128 * 1024, stdin);
        let send = produce(&mut out).and_then(|()| out.flush().context("onefile 压缩输入管道关闭"));
        // 必须在 wait 之前关闭唯一写端。出错时丢弃缓冲，不再向截断归档追加数据。
        drop(out.into_parts());
        send
    })();
    if result.is_err() {
        let _ = child.kill();
    }
    let status = child.wait();
    let completion = result.and_then(|()| {
        let status = status.context("等待 onefile 压缩器失败")?;
        ensure!(
            status.success(),
            "onefile 压缩器失败（{status}），见 pack.stderr.log"
        );
        Ok(())
    });
    if let Err(error) = completion {
        // 仅清理本次独占目录中的半成品；SDK 诊断保留在 work_root。
        match std::fs::remove_file(root.join("payload.br")) {
            Err(cleanup) if cleanup.kind() != ErrorKind::NotFound => {
                return Err(error.context(format!("清理部分压缩载荷失败：{cleanup}")));
            }
            _ => {}
        }
        return Err(error);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 两档位与原文件接口逐字等价；失败不发布压缩残片、通道关闭后确实回收进程。
    #[test]
    fn pipe_matches_file_and_discards_partial_output() -> Result<()> {
        let root = super::super::work_root()?;
        let result = (|| -> Result<()> {
            let dist = root.join("inputs");
            std::fs::create_dir_all(dist.join("资源/empty"))?;
            let app = dist.join("app");
            std::fs::write(&app, "entry")?;
            std::fs::write(dist.join("资源/large"), vec![0x5a; 300_001])?;
            std::fs::write(
                root.join("Pack.csproj"),
                include_str!("../../../runtime/RyuPy.OneFile/Pack.csproj"),
            )?;
            std::fs::write(
                root.join("Pack.cs"),
                include_str!("../../../runtime/RyuPy.OneFile/Pack.cs"),
            )?;
            prepare(&root)?;
            let raw = root.join("payload.raw");
            let packed = root.join("payload.br");
            for profile in [Compression::Optimal, Compression::Balanced] {
                if profile.validate().is_err() {
                    continue;
                }
                // 只在对照臂写入旧明文归档；正式流式臂在无此文件时完成。
                archive::write(&dist, &app, &raw)?;
                let mut old = Command::new(crate::dotnet::dotnet_exe());
                old.arg(root.join("pack-tool/Pack.dll")).current_dir(&root);
                if profile == Compression::Balanced {
                    old.arg("balanced");
                }
                ensure!(old.status()?.success(), "原文件压缩对照失败");
                let expected = std::fs::read(&packed)?;
                std::fs::remove_file(&packed)?;
                std::fs::remove_file(&raw)?;
                archive_to_compressor(&root, &dist, &app, profile)?;
                assert!(!raw.exists());
                assert_eq!(std::fs::read(&packed)?, expected);
                std::fs::remove_file(&packed)?;
            }
            let broken = compress(&root, Compression::Optimal, |out| {
                out.write_all(&vec![0x42; 300_001])?;
                anyhow::bail!("测试：输入生产者提前结束")
            });
            assert!(format!("{:#}", broken.unwrap_err()).contains("输入生产者提前结束"));
            assert!(!packed.exists() && !raw.exists());
            // 已经生成数据后，压缩器本身无法启动/退出同样不能当成成功。
            std::fs::rename(root.join("pack-tool/Pack.dll"), root.join("removed.dll"))?;
            assert!(archive_to_compressor(&root, &dist, &app, Compression::Optimal).is_err());
            assert!(!packed.exists() && !raw.exists());
            Ok(())
        })();
        if result.is_ok() {
            std::fs::remove_dir_all(&root)?;
        }
        result.with_context(|| format!("管道压缩验收现场 {}", root.display()))
    }
}
