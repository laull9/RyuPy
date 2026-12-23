//! 可选的构建期依赖闭包：固定解释器只运行静态收集工具，结果进入既有provider计划。
use super::{Payload, absolute, relative};
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

#[derive(Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Declaration {
    /// 显式安装环境根；支持venv及普通前缀，不在运行时保留环境搜索。
    environment: PathBuf,
    /// 静态入口看不到的插件、动态导入与额外需求，使用PEP508语法。
    #[serde(default)]
    requirements: Vec<String>,
    #[serde(default)]
    dynamic_modules: Vec<String>,
}
#[derive(Default, Deserialize)]
pub(super) struct Closure {
    pub modules: Vec<String>,
    pub payloads: Vec<Payload>,
    pub report: serde_json::Value,
    pub builtins: Option<crate::cil_import_plan::BuiltinInventory>,
}
#[allow(dead_code)]
pub(super) fn collect(
    declaration: Declaration,
    base: &Path,
    root: &Path,
    entry: &Path,
    provided: &[String],
    stdlib: &std::collections::BTreeSet<String>,
) -> Result<Closure> {
    collect_for_version(
        declaration,
        base,
        root,
        SourceInput {
            entry,
            search_paths: &[],
            include_modules: &[],
            delegated_modules: &[],
            dynamic_modules: &[],
            exclude_site_hook: None,
            require_cil_import_plan: false,
        },
        provided,
        stdlib,
        &super::native::version::PythonVersion::new(3, 12, 13),
    )
}

struct CollectRequest<'a> {
    auto_tools: bool,
    environment: &'a Path,
    root: &'a Path,
    source: SourceInput<'a>,
    provided: &'a [String],
    stdlib: &'a std::collections::BTreeSet<String>,
    version: &'a super::native::version::PythonVersion,
    requirements: Vec<String>,
    dynamic_modules: Vec<String>,
}

#[derive(Clone, Copy)]
pub(super) struct SourceInput<'a> {
    pub entry: &'a Path,
    pub search_paths: &'a [PathBuf],
    pub include_modules: &'a [String],
    pub delegated_modules: &'a [String],
    pub dynamic_modules: &'a [String],
    pub exclude_site_hook: Option<&'a str>,
    pub require_cil_import_plan: bool,
}

pub(super) fn collect_for_version(
    declaration: Declaration,
    base: &Path,
    root: &Path,
    source: SourceInput<'_>,
    provided: &[String],
    stdlib: &std::collections::BTreeSet<String>,
    version: &super::native::version::PythonVersion,
) -> Result<Closure> {
    let environment = absolute(base, &declaration.environment)?
        .canonicalize()
        .context("依赖构建环境不存在，请准备固定CPython环境")?;
    let mut dynamic_modules = declaration.dynamic_modules;
    dynamic_modules.extend(source.dynamic_modules.iter().cloned());
    dynamic_modules.sort();
    dynamic_modules.dedup();
    collect_internal(CollectRequest {
        auto_tools: false,
        environment: &environment,
        root,
        source,
        provided,
        stdlib,
        version,
        requirements: declaration.requirements,
        dynamic_modules,
    })
}

pub(super) fn collect_auto(
    environment: &Path,
    root: &Path,
    source: SourceInput<'_>,
    provided: &[String],
    stdlib: &std::collections::BTreeSet<String>,
    version: &super::native::version::PythonVersion,
) -> Result<Closure> {
    collect_internal(CollectRequest {
        auto_tools: true,
        environment,
        root,
        source,
        provided,
        stdlib,
        version,
        requirements: Vec::new(),
        dynamic_modules: source.dynamic_modules.to_vec(),
    })
}

fn collect_internal(req: CollectRequest<'_>) -> Result<Closure> {
    let environment = req.environment.canonicalize()?;
    let executable = if cfg!(windows) {
        let exe = req.root.join("python.exe");
        if exe.is_file() {
            exe
        } else {
            req.root.join("Scripts/python.exe")
        }
    } else {
        let candidates = [
            req.root.join(format!(
                "bin/python{}.{}",
                req.version.major, req.version.minor
            )),
            req.root.join("bin/python3"),
            req.root.join("bin/python"),
        ];
        candidates
            .into_iter()
            .find(|p| p.is_file())
            .unwrap_or_else(|| req.root.join("bin/python3"))
    };
    let cache_root = req
        .auto_tools
        .then(crate::user_cache::user_cache_root)
        .transpose()?;
    let request = serde_json::json!({
        "cache_root": cache_root,
        "require_cil_import_plan": req.source.require_cil_import_plan,
        "environment": req.environment, "entry": req.source.entry.canonicalize()?,
        "requirements": req.requirements, "dynamic_modules": req.dynamic_modules,
        "stdlib": req.stdlib, "provided_modules": req.provided,
        "auto_tools": req.auto_tools, "search_paths": req.source.search_paths,
        "include_modules": req.source.include_modules,
        "exclude_site_hook": req.source.exclude_site_hook,
        "delegated_modules": req.source.delegated_modules,
    });
    // -I -S隔离应用导入；-X utf8固定JSON管道编码，避免Windows中文路径被ANSI解码破坏。
    let script = format!(
        "{}\n{}",
        include_str!("cpython_build_tools.py"),
        include_str!("cpython_dependencies.py")
    );
    let mut child = Command::new(executable)
        .args(["-I", "-X", "utf8", "-S", "-B", "-c", &script])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .context("无法启动固定发行的构建期依赖收集器")?;
    use std::io::Write;
    child
        .stdin
        .take()
        .context("缺少收集器输入管道")?
        .write_all(&serde_json::to_vec(&request)?)?;
    let output = child.wait_with_output()?;
    ensure!(
        output.status.success(),
        "CPython依赖收集失败：{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let mut closure: Closure =
        serde_json::from_slice(&output.stdout).context("依赖收集器输出格式错误")?;
    for payload in &mut closure.payloads {
        // 两侧统一为同一系统规范路径，消除Windows普通盘符与verbatim前缀差异。
        payload.source = payload
            .source
            .canonicalize()
            .context("依赖源文件无法规范化")?;
        relative(&payload.destination)?;
        ensure!(
            payload.source.starts_with(&environment),
            "依赖源越过构建环境：{}",
            payload.source.display()
        );
    }
    Ok(closure)
}
