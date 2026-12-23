
// 此处是两份原样输入的打包合同。选入 subject，alternate 不含函数，必须保持 Legacy。
macro_rules! body_file {
    ($name:literal) => {
        include_str!(concat!(env!("GITHUB_WORKSPACE"), "/tests/validation/ordered_error_native/case/", $name))
    };
}
const EXCERPT: [(&str, &str); 3] = [
    ("main.py", body_file!("main.py")),
    ("alternate.py", fixture!("alternate.py")),
    ("subject.py", body_file!("subject.py")),
];

fn body_root() -> PathBuf {
    root().with_file_name("ordered-error-body")
}

pub(super) fn verify_issued(s: &Session, linked: &LinkedProgram) -> Result<()> {
    let path = s.error_owner.as_ref().context("缺少试验所有者")?;
    let excerpt = *path == body_root().join("subject.py");
    ensure!(s.instance_modules == ["subject"] && (excerpt || *path == root().join("subject.py")));
    for (index, (_, m)) in linked.modules.iter().enumerate() {
        ensure!(m.name == ["__main__", "alternate", "subject"][index]);
        ensure!(m.execution == if index == 2 {
            ModuleExecutionKind::InstanceGlobals
        } else {
            ModuleExecutionKind::LegacySingleton
        });
        if index == 2 { ensure!(m.instance_capabilities.aot_class_guards); }
    }
    verify_shape(linked, excerpt)?;
    let folder = if excerpt { "body" } else { "probe" };
    fs::write(root().parent().unwrap().join("ordered-evidence").join(folder).join("linked.txt"),
        format!("{linked:#?}"))?;
    Ok(())
}

fn package(excerpt: bool) -> Result<()> {
    let (dir, label, items) = if excerpt {
        (body_root(), "body", EXCERPT)
    } else {
        (root(), "probe", INPUTS)
    };
    let temp = dir.parent().unwrap();
    check_files(&dir, items)?;
    let input = dir.join("main.py");
    let resource = temp.join(format!("{label}-resources.json"));
    let evidence = temp.join("ordered-evidence").join(label);
    let out_dir = temp.join(format!("{label}-package"));

    let mut wrong = session(true);
    wrong.instance_modules = vec!["subject".into()];
    wrong.error_owner = Some(dir.join("elsewhere/subject.py"));
    let no_owner = compile_linked(&mut wrong, &input, &[], true, Some(&resource));
    ensure!(no_owner.err().context("错误属主未被拒绝")?.root_cause().to_string().contains("wrong trial owner"));
    ensure!(wrong.diagnostics.is_empty() && !out_dir.exists());

    let mut actual = session(true);
    actual.instance_modules = vec!["subject".into()];
    actual.error_owner = Some(dir.join("subject.py"));
    let options = crate::BuildOptions {
        input,
        out_dir: out_dir.clone(),
        aot: true,
        search_paths: vec![],
    };
    let built = crate::build_onefile(&mut actual, &options, Some(&resource), None);
    fs::write(evidence.join("diagnostics.txt"), actual.render_diagnostics(false))?;
    fs::write(evidence.join("modules.json"), actual.module_environment_report_json()?)?;
    let built = built.with_context(|| actual.render_diagnostics(false))?;
    ensure!(actual.diagnostics.is_empty() && evidence.join("linked.txt").is_file());
    ensure!(built.native_exe == Some(out_dir.join("main.onefile/main")));
    let manifest = built.manifest.context("缺少真实内包清单")?;
    ensure!(manifest.starts_with(out_dir.join("main.dist")));
    fs::copy(manifest, evidence.join("artifact.json"))?;
    check_files(&dir, items)
}

#[test]
fn native_original_probe() -> Result<()> {
    package(false)
}

#[test]
fn native_excerpt_only() -> Result<()> {
    package(true)
}
