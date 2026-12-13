//! 原始发行包只读取证。不是默认编译入口，也不授予跨包、MIR、发射或执行许可。
use super::*;
use serde_json::{Value, json};
use std::path::PathBuf;

fn diagnostics(rows: &[ryupy_base::Diagnostic], source: &SourceModule) -> Result<Vec<Value>> {
    let mut out = Vec::new();
    for d in rows {
        let span = d.primary.span;
        ensure!(span.file == source.parsed.file);
        let byte = span.range.start().to_usize();
        let line = source.text[..byte].bytes().filter(|c| *c == b'\n').count() + 1;
        out.push(json!({"code": d.code, "line": line, "message": d.message, "byte": byte}));
    }
    Ok(out)
}

fn inspect(s: &Session, graph: &Graph<'_>, all: &[SourceModule], owner: &SourceModule) -> Result<Value> {
    let name = &owner.name;
    let plan = module_environments::plan(s, owner, false);
    let info = ModuleInfo {
        name: name.clone(),
        file: owner.file.clone(),
        package: owner.package.clone(),
        resolve_file_at_runtime: true,
        instance_globals: plan.instance_globals(),
        instance_capabilities: plan.capabilities,
        ..Default::default()
    };
    ensure!(info.instance_globals && !plan.automatic && !plan.capabilities.provider_namespace);
    let peers: Vec<_> = all.iter()
        .filter(|m| m.kind == SourceKind::ModuleFile && m.package == owner.package && m.name != *name)
        .map(|m| (m.file.trim_end_matches(".py").to_owned(), m.parsed.file))
        .collect();
    let (_, plain) = ryupy_hir::lower_module(&owner.parsed, &info, &owner.text);
    let (hir, ordered) = ryupy_hir::lower::lower_ordered_contract(
        &owner.parsed, &info, &owner.text, graph, &peers,
    );
    ensure!(hir.info == info && hir.file == owner.parsed.file);
    let body = &hir.functions[hir.main].body;
    let mut edges = Vec::new();
    let mut issued = 0;
    for item in &owner.parsed.module.body {
        let ast::Stmt::ImportFrom(from) = item else { continue };
        if !from.names.iter().any(|a| a.name.as_str() == "*") {
            continue;
        }
        ensure!(from.level == 1 && matches!(&from.names[..], [a] if a.asname.is_none()));
        let member = from.module.as_ref().context("相对目标缺失")?.as_str();
        let target = format!("{}.{member}", info.package);
        let peer = all.iter().find(|m| m.name == target);
        let line = owner.text[..from.range.start().to_usize()].bytes().filter(|c| *c == b'\n').count() + 1;
        let mut matched = false;
        for &id in &body.root {
            let stmt = &body.stmts[id];
            if stmt.range != from.range {
                continue;
            }
            if let StmtKind::ImportFrom { star_explicit: Some(star), .. } = &stmt.kind {
                let Star::Ordered(site) = star else { anyhow::bail!("意外旧槽") };
                let dst = peer.context("未发现目标却签发")?;
                ensure!(!matched && site.member() == member && site.matches(&hir, stmt)
                    && graph.owns(site) && site.edge() == (Span::new(owner.parsed.file, from.range), dst.parsed.file)
                    && dst.kind == SourceKind::ModuleFile && dst.package == info.package
                    && stmt.line as usize == line);
                matched = true;
                issued += 1;
            }
        }
        edges.push(json!({
            "owner": name, "line": line, "target": target, "selected": peer.is_some(),
            "range": [from.range.start().to_usize(), from.range.end().to_usize()],
            "site": matched,
        }));
    }
    let total = hir.functions.iter().map(|(_, f)| f.body.stmts.iter().filter(|(_, stmt)|
        matches!(&stmt.kind, StmtKind::ImportFrom { star_explicit: Some(_), .. })
    ).count()).sum::<usize>();
    ensure!(issued == total, "未记录的星号凭据");
    Ok(json!({
        "owner": name, "file": owner.file, "edges": edges,
        "ordinary_instance_hir": diagnostics(&plain, owner)?,
        "ordered_instance_hir": diagnostics(&ordered, owner)?,
        "classes": hir.classes.len(), "functions": hir.functions.len()
    }))
}

#[test]
fn original_graph_is_read_only() -> Result<()> {
    let temp = PathBuf::from(std::env::var_os("RUNNER_TEMP").context("无工作根")?);
    let source = temp.join("ordered-original-store/pyparsing-3.1.2/pyparsing-3.1.2");
    let input = std::env::current_dir()?;
    // cargo test 的 cwd 是 driver crate，入口则严格使用本次检出中的原始文件。
    ensure!(input == temp.join("ordered-contract/crates/ryupy-driver"));
    let entry = temp.join("ordered-contract/tests/projects/entries/pyparsing_sample.py");
    let mut session = Session {
        experimental_package_globals: true,
        module_environment_policy: ModuleEnvironmentPolicy::ExplicitOnly,
        ..Default::default()
    };
    // 不从 dir 枚举构造“应加载模块”，不补选 diagram 或其它未发现来源。
    let (all, index) = modules::load_program(&mut session, &entry, std::slice::from_ref(&source))?;
    ensure!(index == 0 && all[0].name == "__main__" && !session.diagnostics.has_errors()
        && session.cpython_provider.is_none() && session.cpython_provider_state.plan.is_none());
    let mut direct = Vec::new();
    let mut roles = Vec::new();
    let mut paths = HashSet::new();
    for m in &all {
        let path = &m.resolved_source_path;
        ensure!(!m.candidate && m.hard && m.catalog.is_none() && m.parse_diagnostics.is_empty());
        ensure!(*path == path.canonicalize()? && paths.insert(path) && fs::metadata(path)?.nlink() == 1);
        let db = session.sources.get(m.parsed.file);
        ensure!(path.to_str() == Some(db.name.as_str()) && db.text == m.text && fs::read(path)? == db.text.as_bytes());
        let (fresh, diagnostics) = session.parse_python(m.parsed.file, &db.text)?;
        ensure!(diagnostics.is_empty() && fresh.module == m.parsed.module);
        let relative = path.strip_prefix(&source).ok();
        if m.kind == SourceKind::Entry {
            ensure!(path == &entry && m.package.is_empty());
        } else {
            let mut resolved = source.join(m.name.replace('.', "/"));
            if m.kind == SourceKind::Package {
                resolved.push("__init__.py");
            } else {
                resolved.set_extension("py");
            }
            ensure!(*path == resolved && relative.is_some());
        }
        let selected = m.package == "pyparsing" && (m.name == m.package || m.kind == SourceKind::ModuleFile);
        if selected {
            direct.push(m.name.clone());
        }
        roles.push(json!({"name":m.name, "package":m.package, "path":relative, "probe":selected}));
    }
    // 只读的显式实例比较。原始图保留所有来源，不把诊断结果交给编译或发射入口。
    session.instance_modules = direct;
    let graph = Graph::new(&session.sources);
    let mut report = Vec::new();
    for owner in &all {
        if session.instance_modules.contains(&owner.name) {
            report.push(inspect(&session, &graph, &all, owner)?);
        }
    }
    let out = temp.join("ordered-evidence/original-graph.json");
    fs::write(out, serde_json::to_vec_pretty(&json!({"roles":roles, "modules":report}))?)?;
    Ok(())
}
