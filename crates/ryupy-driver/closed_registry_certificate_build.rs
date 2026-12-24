//! 一次编译器构建的私有.NET SDK证书；任何未知只禁用新显式profile，旧编译/运行路径不消费证书。
use std::{ffi::OsStr, io, path::Path, process::Command};

pub(crate) fn build(workspace: &Path, output: &Path, runtime: &Path, dotnet: &OsStr) {
    println!("cargo:rerun-if-changed=closed_registry_certificate_build.rs");
    println!("cargo:rerun-if-changed=closed_registry_certificate/Program.cs");
    println!("cargo:rerun-if-changed=closed_registry_certificate/Registry.csproj");
    let destination = output.join("closed_native_registry.json");
    std::fs::write(&destination, "null").expect("初始化显式注册证书文件");
    if std::env::var("HOST").as_deref() != Ok("x86_64-unknown-linux-gnu")
        || std::env::var("TARGET").as_deref() != Ok("x86_64-unknown-linux-gnu")
        || std::env::vars_os().any(|(key, _)| {
            key.to_str()
                .is_some_and(|k| k.starts_with("CARGO_FEATURE_") && k != "CARGO_FEATURE_DEFAULT")
        })
    {
        return;
    }
    let run = (|| -> io::Result<()> {
        let version = Command::new(dotnet)
            .arg("--version")
            .current_dir(workspace)
            .output()?;
        if !version.status.success()
            || String::from_utf8_lossy(&version.stdout).trim() != "10.0.403"
        {
            return Err(io::Error::other("native package audit SDK unavailable"));
        }
        let project =
            workspace.join("crates/ryupy-driver/closed_registry_certificate/Registry.csproj");
        let artifacts = output.join("closed-registry-dotnet");
        let build = Command::new(dotnet)
            .arg("build")
            .arg(&project)
            .args(["-c", "Release", "-nologo", "-v", "q", "--artifacts-path"])
            .arg(&artifacts)
            .arg(format!("-p:RuntimeDir={}", runtime.display()))
            .env("MSBUILDDISABLENODEREUSE", "1")
            .env("DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER", "1")
            .output()?;
        if !build.status.success() {
            return Err(io::Error::other(format!(
                "certificate build failed: {}",
                String::from_utf8_lossy(&build.stderr)
            )));
        }
        let host = artifacts.join("bin/Registry/release/Registry.dll");
        let home = output.join("closed-registry-home");
        let temp = output.join("closed-registry-tmp");
        std::fs::create_dir_all(&home)?;
        std::fs::create_dir_all(&temp)?;
        let mut command = Command::new(dotnet);
        command
            .arg(&host)
            .arg(workspace)
            .arg(runtime.join("RyuPy.Runtime.dll"))
            .arg(&destination)
            .current_dir(&home)
            .env_clear()
            .env("HOME", &home)
            .env("TMPDIR", &temp)
            .env("LC_ALL", "C.UTF-8");
        if let Some(path) = std::env::var_os("PATH") {
            command.env("PATH", path);
        }
        if let Some(root) = std::env::var_os("DOTNET_ROOT") {
            command.env("DOTNET_ROOT", root);
        }
        let result = command.output()?;
        if !result.status.success() {
            return Err(io::Error::other(format!(
                "certificate audit failed: {}",
                String::from_utf8_lossy(&result.stderr)
            )));
        }
        Ok(())
    })();
    if let Err(error) = run {
        std::fs::write(&destination, "null").expect("拒绝未知显式注册证书");
        let _ = std::fs::write(
            output.join("closed-native-registry.failure.log"),
            error.to_string(),
        );
    }
}
