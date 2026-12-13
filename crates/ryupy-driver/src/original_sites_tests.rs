//! 取证：真实 resolver、来源坐标、别名和逐模块普通实例 HIR。
//! 不构造星号许可或 MIR；这里的分组并不是产品诊断的先后顺序。
use crate::{
    ModuleEnvironmentPolicy, Session, module_environments,
    modules::{self, SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use ryupy_base::{Label, TextRange};
use ryupy_syntax::ast;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, fs, os::unix::fs::MetadataExt, path::Path};

fn bytes(range: TextRange) -> [usize; 2] {
    [range.start().to_usize(), range.end().to_usize()]
}

fn report(s: &Session, graph: &BTreeMap<&str, u32>, m: &SourceModule) -> Result<Value> {
    let file = m.parsed.file;
    let path = &m.resolved_source_path;
    let stored = s.sources.get(file);
    ensure!(path == &path.canonicalize()? && fs::metadata(path)?.nlink() == 1);
    ensure!(
        path.to_str() == Some(stored.name.as_str())
            && stored.text == m.text
            && fs::read(path)? == stored.text.as_bytes()
    );
    let (fresh, errors) = s.parse_python(file, &stored.text)?;
    ensure!(errors.is_empty() && fresh.module == m.parsed.module);
    let mut sites = Vec::new();
    for statement in &m.parsed.module.body {
        let (kind, level, raw, aliases, range) = match statement {
            ast::Stmt::Import(x) => ("import", 0, None, &x.names, x.range),
            ast::Stmt::ImportFrom(x) => (
                "from",
                x.level,
                x.module.as_ref().map(|n| n.as_str()),
                &x.names,
                x.range,
            ),
            _ => continue,
        };
        let line = m.text[..range.start().to_usize()]
            .bytes()
            .filter(|b| *b == b'\n')
            .count()
            + 1;
        let names: Vec<_> = aliases
            .iter()
            .map(|a| {
                json!([
                    a.name.as_str(),
                    a.asname.as_ref().map(|n| n.as_str()),
                    bytes(a.range)
                ])
            })
            .collect();
        let target = if level == 0 {
            None
        } else {
            let name = ryupy_hir::imports::absolute_module(raw, level, &m.package)
                .context("invalid level")?;
            Some(json!([name, graph.get(name.as_str())]))
        };
        sites.push(json!([line, kind, level, raw, names, bytes(range), target]));
    }
    let plan = module_environments::plan(s, m, false);
    let info = ryupy_hir::ModuleInfo {
        name: m.name.clone(),
        package: m.package.clone(),
        file: m.file.clone(),
        resolve_file_at_runtime: true,
        instance_globals: plan.instance_globals(),
        instance_capabilities: plan.capabilities,
        ..Default::default()
    };
    ensure!(!plan.automatic && !plan.capabilities.provider_namespace);
    let (hir, diagnostics) = ryupy_hir::lower_module(&m.parsed, &info, &m.text);
    ensure!(hir.file == file && hir.info == info);
    let label = |l: &Label| {
        json!([
            l.span.file.into_raw().into_u32(),
            bytes(l.span.range),
            l.message
        ])
    };
    let errors: Vec<_> = diagnostics
        .iter()
        .map(|d| {
            json!({
                "code":d.code,"error":d.is_error(),"message":d.message,"primary":label(&d.primary),
                "secondary":d.secondary.iter().map(label).collect::<Vec<_>>(),"notes":d.notes,
                "deferred":format!("{:?}",d.deferred_failure),
            })
        })
        .collect();
    Ok(
        json!({"id":file.into_raw().into_u32(),"package":m.package,"instance":plan.instance_globals(),
        "sha256":format!("{:x}",Sha256::digest(m.text.as_bytes())),"sites":sites,"hir":errors}),
    )
}

#[test]
#[ignore = "needs the signed source-plan workflow inputs"]
fn resolved_sources() -> Result<()> {
    let root = std::env::var_os("RYUPY_TEST_SOURCE_ROOT").context("missing root")?;
    let input = std::env::var_os("RYUPY_TEST_SOURCE_ENTRY").context("missing entry")?;
    let root = Path::new(&root);
    let entry = Path::new(&input);
    let mut s = Session {
        module_environment_policy: ModuleEnvironmentPolicy::ExplicitOnly,
        ..Default::default()
    };
    // 先由真实原生闭图发现源码。不可用目录枚举、CP 日志或预填 include 补齐图。
    let (all, index) = modules::load_build_graph(&mut s, entry, &[root.to_owned()], true)?;
    ensure!(
        index == 0 && all[0].name == "__main__" && !s.diagnostics.has_errors(),
        "{}",
        s.render_diagnostics(false)
    );
    ensure!(s.cpython_provider.is_none() && s.cpython_provider_state.plan.is_none());
    let mut graph = BTreeMap::new();
    for m in &all {
        ensure!(m.hard && !m.candidate && m.catalog.is_none() && m.parse_diagnostics.is_empty());
        let expected = match m.kind {
            SourceKind::Entry => entry.to_owned(),
            SourceKind::Package => root.join(m.name.replace('.', "/")).join("__init__.py"),
            SourceKind::ModuleFile => root.join(m.name.replace('.', "/")).with_extension("py"),
        };
        ensure!(
            expected == m.resolved_source_path
                && graph
                    .insert(m.name.as_str(), m.parsed.file.into_raw().into_u32())
                    .is_none()
        );
    }
    // 仅投影普通实例 HIR，不给 CLI 传这些名字，也不从任何诊断授予导入权限。
    s.experimental_package_globals = true;
    s.instance_modules = all.iter().skip(1).map(|m| m.name.clone()).collect();
    let mut rows = BTreeMap::new();
    for m in &all {
        rows.insert(m.name.as_str(), report(&s, &graph, m)?);
    }
    println!("\nSOURCE_RECEIPT {}", serde_json::to_string(&rows)?);
    Ok(())
}
