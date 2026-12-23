//! 单文件源码测试：在仓库外编译 .NET 解析器负例，禁止向源码目录写入生成产物。
use super::*;
#[test]
fn payload_boundaries() -> Result<()> {
    let root = work_root()?;
    let result = (|| -> Result<()> {
        std::fs::write(
            root.join("Payload.cs"),
            include_str!("../../../runtime/RyuPy.OneFile/Payload.cs"),
        )?;
        std::fs::write(
            root.join("DecodedPayloadStream.cs"),
            include_str!("../../../runtime/RyuPy.OneFile/DecodedPayloadStream.cs"),
        )?;
        std::fs::write(
            root.join("Tests.cs"),
            include_str!("../../../runtime/RyuPy.OneFile/Tests.cs"),
        )?;
        std::fs::write(
            root.join("Tests.csproj"),
            "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><RollForward>Major</RollForward><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>",
        )?;
        sdk(
            &root,
            "tests",
            &["run", "--project", "Tests.csproj", "-c", "Release"],
        )
    })();
    if result.is_ok() {
        std::fs::remove_dir_all(&root)?;
    }
    result.with_context(|| format!("onefile 测试失败，现场 {}", root.display()))
}

#[test]
fn rejects_links_and_output_inside_payload() -> Result<()> {
    let root = work_root()?;
    let result = (|| -> Result<()> {
        std::fs::write(root.join("entry"), "input")?;
        assert!(package(&root, &root.join("entry"), &root.join("output")).is_err());
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink("entry", root.join("alias"))?;
            assert!(archive::write(&root, &root.join("entry"), &root.join("raw")).is_err());
        }
        Ok(())
    })();
    std::fs::remove_dir_all(&root)?;
    result
}

fn run_process_fixture(binary: &Path, root: &Path) -> Result<std::process::Output> {
    use std::io::Write;
    use std::process::Stdio;
    let mut child = Command::new(binary)
        .args(["space value", "中文", "", "line\nbreak"])
        .env("PATH", "")
        .current_dir(root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    child
        .stdin
        .take()
        .context("缺 stdin")?
        .write_all(b"stdin\nbytes")?;
    Ok(child.wait_with_output()?)
}

/// 显式运行真实双层 NativeAOT 发布；需要同宿主 SDK 与原生链接器。
#[test]
#[ignore = "真实 NativeAOT 发布：显式运行 onefile_native_process --ignored"]
fn onefile_native_process() -> Result<()> {
    let root = work_root()?;
    let result = (|| -> Result<()> {
        let source = root.join("source");
        let dist = root.join("fixture.dist");
        std::fs::create_dir(&source)?;
        std::fs::write(
            source.join("Program.cs"),
            include_str!("../../../runtime/RyuPy.OneFile/Fixture.cs"),
        )?;
        std::fs::write(
            source.join("Fixture.csproj"),
            "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><RollForward>Major</RollForward><ImplicitUsings>enable</ImplicitUsings><PublishAot>true</PublishAot></PropertyGroup></Project>",
        )?;
        sdk(
            &source,
            "fixture",
            &[
                "publish",
                "Fixture.csproj",
                "-c",
                "Release",
                "-o",
                dist.to_str().context("临时路径不是UTF-8")?,
            ],
        )?;
        std::fs::write(dist.join("资源.txt"), "资源成功")?;
        let inner = dist.join(if cfg!(windows) {
            "Fixture.exe"
        } else {
            "Fixture"
        });
        // Windows 的短路径、长路径和扩展路径可指向同一 cwd。先验证裸进程的文件身份，
        // 再以它的原始输出字节验证封装，不在比较过程中改写换行或路径。
        let direct = run_process_fixture(&inner, &root)?;
        ensure!(direct.status.code() == Some(37), "裸进程退出码不符");
        let stdout = std::str::from_utf8(&direct.stdout)?.replace("\r\n", "\n");
        let (cwd, tail) = stdout.split_once('\n').context("裸进程缺 cwd")?;
        ensure!(
            Path::new(cwd).canonicalize()? == root.canonicalize()?,
            "裸进程 cwd 不符"
        );
        ensure!(
            tail == "c3BhY2UgdmFsdWU=\n5Lit5paH\n\nbGluZQpicmVhaw==\n资源成功\nstdin\nbytes",
            "裸进程参数、资源或 stdin 不符"
        );
        let direct_dir = std::str::from_utf8(&direct.stderr)?.trim();
        ensure!(
            Path::new(direct_dir).canonicalize()? == dist.canonicalize()?,
            "裸进程目录不符"
        );
        let binary = package(
            &dist,
            &inner,
            &root.join(if cfg!(windows) {
                "独立 单文件.exe"
            } else {
                "独立 单文件"
            }),
        )?;
        std::fs::remove_dir_all(&dist)?;
        std::fs::remove_dir_all(&source)?;
        let mut workers = Vec::new();
        for _ in 0..4 {
            let binary = binary.clone();
            let root = root.clone();
            let stdout = direct.stdout.clone();
            workers.push(std::thread::spawn(move || -> Result<String> {
                let output = run_process_fixture(&binary, &root)?;
                ensure!(
                    output.status.code() == Some(37),
                    "子退出码改变：{:?}",
                    output
                );
                ensure!(output.stdout == stdout, "OneFile 与裸进程输出字节不一致");
                let extracted = String::from_utf8(output.stderr)?.trim().to_owned();
                let path = Path::new(&extracted);
                ensure!(
                    extracted.lines().count() == 1 && path.is_absolute(),
                    "解包目录输出不符"
                );
                ensure!(
                    path.file_name()
                        .is_some_and(|name| name.to_string_lossy().starts_with("ryupy-onefile-")),
                    "不是私有解包目录"
                );
                ensure!(!path.try_exists()?, "正常退出后解包目录仍存在");
                Ok(extracted)
            }));
        }
        let mut paths = std::collections::HashSet::new();
        for worker in workers {
            let path = worker
                .join()
                .map_err(|_| anyhow::anyhow!("进程验收线程失败"))??;
            ensure!(paths.insert(path), "并发进程复用了解包目录");
        }
        Ok(())
    })();
    if result.is_ok() {
        std::fs::remove_dir_all(&root)?;
    }
    result.with_context(|| format!("NativeAOT onefile 验收现场 {}", root.display()))
}

#[test]
fn onefile_compression_streams_both_profiles_without_changing_default() {
    assert_eq!(Compression::default(), Compression::Optimal);
    assert_eq!(Compression::Optimal.pack_args(), &["--stdin"]);
    assert_eq!(Compression::Balanced.pack_args(), &["--stdin", "balanced"]);
    assert_eq!(
        Compression::Balanced.validate().is_ok(),
        cfg!(all(
            target_os = "linux",
            target_arch = "x86_64",
            target_env = "gnu"
        ))
    );
}
