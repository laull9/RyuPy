//! 仅编入 driver 单测。真实 Session、实际来源、实际 EH 与匹配 ABI；无 CLI 选择权。
use crate::{ModuleEnvironmentPolicy, Session, compile_linked, modules};
use anyhow::{Context, Result, ensure};
use ryupy_mir::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, Operand, RegionKind,
    RuntimeFn, Rvalue, Statement,
};
use std::fs;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};

macro_rules! fixture {
    ($file:literal) => {
        include_str!(concat!(env!("GITHUB_WORKSPACE"), "/tests/validation/ordered_error/case/", $file))
    };
}
const INPUTS: [(&str, &str); 3] = [
    ("main.py", fixture!("main.py")),
    ("alternate.py", fixture!("alternate.py")),
    ("subject.py", fixture!("subject.py")),
];

fn root() -> PathBuf {
    PathBuf::from(std::env::var_os("RUNNER_TEMP").unwrap()).join("ordered-error-input")
}

fn session(enabled: bool) -> Session {
    Session {
        instance_modules: vec!["alternate".into(), "subject".into()],
        module_environment_policy: ModuleEnvironmentPolicy::ExplicitOnly,
        error_owner: enabled.then(|| root().join("subject.py")),
        ..Default::default()
    }
}

fn inventory(dir: &Path) -> Result<()> {
    ensure!(dir.is_absolute() && dir.canonicalize()?.as_os_str() == dir.as_os_str());
    ensure!(fs::read_dir(dir)?.count() == INPUTS.len());
    for (name, data) in INPUTS {
        let path = dir.join(name);
        let info = fs::symlink_metadata(&path)?;
        ensure!(info.is_file() && info.nlink() == 1 && fs::read(path)? == data.as_bytes());
    }
    Ok(())
}

pub(super) fn selected(s: &Session, m: &modules::SourceModule) -> Result<bool> {
    let Some(path) = &s.error_owner else { return Ok(false) };
    if m.name != "subject" { return Ok(false); }
    let dir = root();
    inventory(&dir)?;
    ensure!(path.as_os_str() == dir.join("subject.py").as_os_str(), "wrong trial owner");
    ensure!(m.resolved_source_path.as_os_str() == path.as_os_str()
        && m.file == "subject.py" && m.kind == modules::SourceKind::ModuleFile
        && m.package.is_empty() && m.hard && !m.candidate && m.catalog.is_none()
        && m.resource_discovery.is_none() && m.parse_diagnostics.is_empty());
    ensure!(s.instance_modules == ["alternate", "subject"] && !s.fixed_binding_build
        && s.module_environment_policy == ModuleEnvironmentPolicy::ExplicitOnly
        && !s.experimental_package_globals && !s.native_aot_package && !s.instance_direct_globals
        && !s.trace_product_v1 && !s.experimental_stock_module_namespaces
        && !s.experimental_stock_thin_functions && !s.cpython_entry && s.cpython_provider.is_none()
        && s.cpython_provider_state.plan.is_none() && s.cpython_dynamic_modules.is_empty()
        && s.cpython_modules.is_empty() && s.sources.iter().count() == INPUTS.len());
    for (name, data) in INPUTS {
        let file = dir.join(name);
        let mut rows = s.sources.iter().filter(|(_, source)| Some(source.name.as_str()) == file.to_str());
        let (id, actual) = rows.next().context("来源未登记")?;
        ensure!(rows.next().is_none() && actual.text == data);
        if name == "subject.py" {
            let (fresh, diagnostics) = s.parse_python(id, &actual.text)?;
            ensure!(m.parsed.file == id && actual.text == m.text
                && diagnostics.is_empty() && fresh.module == m.parsed.module);
        }
    }
    Ok(true)
}

fn verify(program: &LinkedProgram) -> Result<()> {
    ensure!(program.modules.len() == 3 && program.external_provider.is_none()
        && program.trace_product.is_none() && program.candidate_modules.is_empty());
    let m = program.modules.iter().find(|(_, m)| m.name == "subject").context("实际模块")?.1;
    ensure!(m.execution == ModuleExecutionKind::InstanceGlobals && m.protected_exports.is_empty()
        && m.instance_capabilities.ordinary_name_handlers && m.file == "subject.py");
    let init = &program.functions[m.init];
    ensure!(init.module_state_source == Some(InstanceStateSource::ModuleEntryParameter));
    let mut candidates = program.functions.iter().filter(|(_, f)|
        f.source_file == m.file && f.name == "probe");
    let (_, f) = candidates.next().context("真实处理函数")?;
    let state = f.module_state.context("缺少实例参数")?;
    ensure!(candidates.next().is_none() && f.params.contains(&state)
        && f.module_state_source == Some(InstanceStateSource::FunctionParameter)
        && f.instance_capabilities == m.instance_capabilities
        && f.body.source_handler_contracts.len() == 1);
    let region = f.body.regions.iter().find(|r| r.source_handler_chain == Some(0))
        .context("实际捕获区")?;
    ensure!(region.kind == RegionKind::CatchAll);
    let original = region.exc_local.context("原异常")?;
    let mut load = None;
    let mut attr = None;
    let mut entered = false;
    let mut matches = 0;
    for (block, row) in f.body.blocks.iter() {
        for stmt in &row.stmts {
            let Statement::Assign {dest, value: Rvalue::Call {callee: Callee::Runtime(op), args}}
                = stmt else { continue };
            match op {
                RuntimeFn::HandlerEnterGuard => {
                    ensure!(args.as_slice() == [Operand::Local(original)] && !entered);
                    entered = true;
                }
                RuntimeFn::InstanceLoadName if matches!(args.last(),Some(Operand::Const(Constant::Str(s))) if s == "re") => {
                    ensure!(entered && load.is_none() && args.as_slice() == [Operand::Local(state),
                        Operand::Const(Constant::Str("re".into()))]);
                    load = Some((block, *dest));
                }
                RuntimeFn::DynGetAttr => {
                    let (b, receiver) = load.context("未先读本模块")?;
                    ensure!(b == block && attr.is_none() && args.as_slice() == [Operand::Local(receiver),
                        Operand::Const(Constant::Str("error".into()))]);
                    attr = Some((block, *dest));
                }
                RuntimeFn::ExceptionMatch => {
                    let (b, target) = attr.context("未读取实际目标")?;
                    ensure!(args.len() == 2 && args[0] == Operand::Local(original));
                    if matches == 0 {
                        ensure!(b == block && args[1] == Operand::Local(target));
                    }
                    matches += 1;
                }
                _ => {}
            }
        }
    }
    ensure!(matches == 2);
    Ok(())
}

#[test]
fn immutable_ordinary_owner_and_real_dispatch() -> Result<()> {
    let temp = root();
    let input = temp.join("main.py");
    inventory(&temp)?;
    let mut plain = session(false);
    ensure!(compile_linked(&mut plain, &input, &[], false, None).is_err());
    ensure!(plain.render_diagnostics(false).contains("实例模块首切暂不支持非Name/bare except目标"));
    let mut wrong = session(true);
    wrong.error_owner = Some(temp.join("elsewhere/subject.py"));
    let rejected = compile_linked(&mut wrong, &input, &[], false, None);
    ensure!(rejected.err().context("wrong owner admitted")?.root_cause().to_string().contains("wrong trial owner")
        && wrong.diagnostics.is_empty());
    let mut actual = session(true);
    let (linked, _, _) = compile_linked(&mut actual, &input, &[], false, None)
        .with_context(|| actual.render_diagnostics(false))?;
    ensure!(actual.diagnostics.is_empty());
    verify(&linked)?;
    let options = ryupy_codegen_cil::EmitOptions {
        assembly_name: "LateError".into(),
        entry_source_path: Some(input.to_string_lossy().into_owned()),
    };
    let image = ryupy_codegen_cil::emit_assembly(&linked, &options)
        .map_err(|error| anyhow::anyhow!("{error:?}"))?;
    ensure!(image.starts_with(b"MZ"));
    inventory(&temp)?;
    let output = temp.parent().unwrap().join("ordered-evidence");
    fs::write(output.join("LateError.dll"), image)?;
    fs::write(output.join("LateError.runtimeconfig.json"), ryupy_codegen_cil::runtimeconfig::render())?;
    fs::write(output.join("default.txt"), plain.render_diagnostics(false))?;
    fs::write(output.join("modules.json"), actual.module_environment_report_json()?)?;
    fs::write(output.join("linked.txt"), format!("{linked:#?}"))?;
    Ok(())
}

#[test]
fn scope_tuple_and_non_name_receiver_stay_closed() {
    let original = fixture!("subject.py");
    let mut info = ryupy_hir::ModuleInfo {
        name: "subject".into(), file: "subject.py".into(), resolve_file_at_runtime: true,
        instance_globals: true, ..Default::default()
    };
    info.instance_capabilities.ordinary_name_handlers = true;
    info.instance_capabilities.relative_from_import = true;
    for source in [
        original.replace("re.error", "(re.error, TypeError)"),
        original.replace("re.error", "re.inner.error"),
        original.replace("re.error", "make().error"),
        original.replace("re.error", "other.error"),
        original.replace("action()", "yield action()"),
        "import re\ntry:\n    pass\nexcept re.error:\n    pass\n".into(),
        "import re\nclass A:\n    try:\n        pass\n    except re.error:\n        pass\n".into(),
    ] {
        let mut db = ryupy_base::SourceDb::default();
        let id = db.add("subject.py", &source);
        let (parsed, errors) = ryupy_syntax::parse(id, &source);
        assert!(errors.is_empty(), "{errors:?}");
        let (_, d) = ryupy_hir::lower::lower_single_attribute(&parsed, &info, &source, &[]);
        assert!(d.iter().any(|row| row.code == Some("E0100")
            && (row.message.contains("非Name/bare except目标") || row.message.contains("生成器或类体源码except handler"))),
            "{source}: {d:?}");
    }
}
