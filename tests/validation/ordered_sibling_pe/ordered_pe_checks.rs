//! 五个私有 PE：普通无标记、真实覆盖、重复导入、缺项前缀与动态属性拒绝。
use super::*;
use ryupy_codegen_cil as cil;
use ryupy_mir::ordered_trial::Trial as PeTrial;
use std::path::Path;

fn inputs(case: &str) -> Result<Trial> {
    let root = Root::new("ordered-pe");
    fs::create_dir(root.join("pkg"))?;
    let start = "import pkg\nprint(pkg.before is pkg.core.before, pkg.mid, pkg.after, pkg.late)\n";
    let mut core = String::from(
        "import re\nbefore = re\nfrom .left import *\nmid = re\nfrom .last import *\nafter = re\nlate = label\n"
    );
    let last = match case {
        "positive" => "print('last')\n__all__ = ['re']\nre = 30\nlabel = 40\n",
        "repeat" => {
            core.push_str("from .left import *\nafter = re\n");
            "print('last')\n__all__ = ['re']\nre = 30\nlabel = 40\n"
        }
        "absent" => "print('last')\n__all__ = ['re', 'missing']\nre = 30\nlabel = 40\n",
        "hook" => "print('last')\n__getattr__ = 7\nre = 30\nlabel = 40\n",
        _ => anyhow::bail!("未登记用例"),
    };
    for (path, text) in [
        ("main.py", start),
        ("pkg/__init__.py", "from .core import *\n"),
        ("pkg/core.py", core.as_str()),
        ("pkg/left.py", "print('left')\nre = 10\nlabel = 20\n"),
        ("pkg/last.py", last),
    ] {
        fs::write(root.join(path), text)?;
    }
    Trial::load(root, "pkg", &["core", "left", "last"])
}

fn modules(f: &Frozen<'_>) -> Result<Vec<Module>> {
    let entry = &f.0.sources[0];
    let info = ModuleInfo {
        name: entry.name.clone(), file: entry.file.clone(),
        resolve_file_at_runtime: true, ..Default::default()
    };
    let (main, d) = ryupy_hir::lower_module(&entry.parsed, &info, &entry.text);
    ensure!(d.is_empty(), "{d:?}");
    let mut units = vec![main];
    for source in &f.0.sources[1..] {
        let (hir, _) = f.lower(&source.name)?;
        units.push(hir);
    }
    Ok(units)
}

fn options(name: &str) -> cil::EmitOptions {
    cil::EmitOptions { assembly_name: name.to_owned(), entry_source_path: None }
}

// 对照保留同类实例 ABI；不能仅用完全没有实例的程序证明未引用额外冷 helper。
fn ordinary() -> Result<Vec<u8>> {
    let root = Root::new("ordered-plain");
    fs::create_dir(root.join("pkg"))?;
    fs::write(root.join("main.py"), "import pkg\nprint(pkg.n)\n")?;
    fs::write(root.join("pkg/__init__.py"), "n = 9\n")?;
    let t = Trial::load(root, "pkg", &[])?;
    let f = t.freeze()?;
    let units = modules(&f)?;
    ensure!(PeTrial::build(&f.1, &units).is_err());
    let mut ready = Vec::new();
    for (i, hir) in units.iter().enumerate() {
        let source = &t.sources[i];
        let plan = module_environments::plan(&t.session, source, false);
        let (types, d) = ryupy_ty::check_module(hir);
        ensure!(d.is_empty());
        let (p, exports, d) = mir::build_program(hir, &types);
        ensure!(d.is_empty());
        mir::source_provenance::require_program(&p).map_err(|e| anyhow::anyhow!("{e:?}"))?;
        ready.push((p, mir::UnitMeta {
            instance_capabilities: plan.capabilities, execution: plan.execution,
            environment_reason: plan.reason, file_backed_by_global: true,
            protected_exports: vec![], exports, is_package: i == 1, name: source.name.clone(),
            package: source.package.clone(), file: source.file.clone(),
            location: mir::ModuleLocation::SourceAbsolute(source.resolved_source_path.display().to_string()),
        }));
    }
    Ok(cil::emit_source_assembly(&mir::link(ready, 0), &options("ordinary"))?)
}

fn save(path: &Path, name: &str, bytes: &[u8]) -> Result<()> {
    ensure!(bytes.starts_with(b"MZ"));
    fs::write(path.join(format!("{name}.dll")), bytes)?;
    fs::write(path.join(format!("{name}.runtimeconfig.json")), cil::runtimeconfig::render())?;
    Ok(())
}

#[test]
fn only_the_original_graph_can_issue_an_ordered_pe() -> Result<()> {
    let a = inputs("positive")?;
    let b = inputs("positive")?;
    let f = a.freeze()?;
    let other = b.freeze()?;
    let mut units = modules(&f)?;
    ensure!(PeTrial::build(&other.1, &units).is_err(), "同编号的别图误签");
    let missing = units.pop().context("缺少尾模块")?;
    ensure!(PeTrial::build(&f.1, &units).is_err(), "目标丢失");
    units.push(missing);
    let index = units.iter().position(|h| h.info.name == "pkg.core").context("缺调用者")?;
    units[index].info.instance_capabilities.provider_namespace = true;
    ensure!(PeTrial::build(&f.1, &units).is_err(), "不得切换为 provider");
    let mut changed = modules(&f)?;
    let main = changed[index].main;
    changed[index].functions[main].body.root.clear();
    ensure!(PeTrial::build(&f.1, &changed).is_err(), "移除原 HIR 有序边");
    let units = modules(&f)?;
    let proof = PeTrial::build(&f.1, &units).map_err(anyhow::Error::msg)?;
    ensure!(matches!(cil::emit_source_assembly(proof.linked(), &options("denied")),
        Err(cil::CodegenError::Unsupported(m)) if m.contains("有序星号")));
    Ok(())
}

#[test]
fn generate_source_bound_images() -> Result<()> {
    let output = std::path::PathBuf::from(std::env::var_os("ORDERED_PE_OUTPUT").context("需要专用临时根")?);
    let temp = std::path::PathBuf::from(std::env::var_os("RUNNER_TEMP").context("需要临时目录")?);
    ensure!(output == temp.join("ordered-pe-images") && !output.exists());
    fs::create_dir(&output)?;
    save(&output, "ordinary", &ordinary()?)?;
    for name in ["positive", "repeat", "absent", "hook"] {
        let t = inputs(name)?;
        let f = t.freeze()?;
        let units = modules(&f)?;
        let proof = PeTrial::build(&f.1, &units).map_err(anyhow::Error::msg)?;
        let bytes = cil::emit_ordered_probe(&proof, &options(name))?;
        save(&output, name, &bytes)?;
        let oracle = temp.join(format!("ordered-oracle-{name}"));
        fs::create_dir(&oracle)?;
        fs::create_dir(oracle.join("pkg"))?;
        for source in &t.sources {
            let path = source.resolved_source_path.strip_prefix(t.root.as_path())?;
            fs::write(oracle.join(path), &source.text)?;
        }
    }
    Ok(())
}
