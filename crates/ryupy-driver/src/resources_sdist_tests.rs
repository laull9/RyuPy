//! 异名分发、独立根、真实编译/冻结对照。所有探针使用私有路径，永不执行 setup.py。
use super::*;
use crate::{Session, test_temp::Root};
use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};

const SETUP: &str = "from setuptools import setup\nsetup(name='glyphs', packages=['glyphs','glyphs.art'], package_data={'glyphs.art':['*.flf']})\n";
const INDEX: &str = "setup.py\nglyphs/__init__.py\nglyphs/art/__init__.py\nglyphs/art/print.flf\n";
const FONT: &str = "flf2a$ 1 1 5 0 0\na@\n";
const FILE: &str = "glyphs/art/print.flf";

fn tree(root: &Path) {
    fs::create_dir_all(root.join("glyphs/art")).unwrap();
    fs::create_dir_all(root.join("glyphs.egg-info")).unwrap();
    for (file, body) in [
        ("entry.py", "import glyphs\n"),
        (
            "glyphs/__init__.py",
            "import importlib.resources\ndef home():\n return importlib.resources.files('glyphs.art')\n",
        ),
        ("glyphs/art/__init__.py", "# package\n"),
        ("setup.py", SETUP),
        ("glyphs.egg-info/SOURCES.txt", INDEX),
        ("glyphs.egg-info/top_level.txt", "glyphs\n"),
        (
            "glyphs.egg-info/PKG-INFO",
            "Metadata-Version: 2.1\nName: glyphs\nVersion: 2\n",
        ),
        (FILE, FONT),
        ("glyphs/art/not-exported.flf", "must not be included"),
    ] {
        fs::write(root.join(file), body).unwrap();
    }
}
fn compile(
    root: &Path,
    sess: &mut Session,
    request: Option<&Path>,
) -> Result<Option<ResourcePlan>> {
    sess.default_source_state.aot_request = true;
    Ok(crate::compile_linked(sess, &root.join("entry.py"), &[], true, request)?.2)
}
fn plan(root: &Path) -> Result<Option<ResourcePlan>> {
    compile(root, &mut Session::default(), None)
}
#[test]
fn exported_only_and_explicit_precedence() {
    let root = Root::new("sdist-data");
    tree(&root);
    let mut session = Session::default();
    let p = compile(&root, &mut session, None).unwrap().unwrap();
    let report: serde_json::Value =
        serde_json::from_slice(&session.module_environment_report_json().unwrap()).unwrap();
    let records: Vec<_> = report["modules"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|x| x.get("resource_discovery"))
        .collect();
    assert_eq!(
        records,
        [
            &serde_json::json!({"anchor":"glyphs.art","source":"glyphs","reason":"sdist-literal-package-data"})
        ]
    );
    let s = p.stage(&root).unwrap();
    assert_eq!(s.records.len(), 1);
    assert!(
        s.records[0]
            .relative_path
            .ends_with("/glyphs/art/print.flf")
    );
    assert_eq!(s.records[0].consumer_module_ids, [2]);
    let file = root.join("recipe.json");
    fs::write(
        &file,
        r#"{"schema_version":1,"modules":[{"module":"glyphs.art","files":[]}]}"#,
    )
    .unwrap();
    assert!(compile(&root, &mut Session::default(), Some(&file)).is_err());
    let mut explicit = Session {
        include_modules: vec!["glyphs.art".into()],
        ..Default::default()
    };
    assert!(
        compile(&root, &mut explicit, Some(&file))
            .unwrap()
            .unwrap()
            .claims
            .is_empty()
    );
}
#[test]
fn static_spelling_is_not_enough_for_dynamic_or_ambiguous_declarations() {
    for bad in [
        format!("banner = {SETUP:?}"),
        format!("# {}", SETUP.replace('\n', "\n# ")),
        SETUP.replace("setup(name", "if flag:\n from unknown import *\nsetup(name"),
        SETUP.replace("setup(name", "setup(**extra, name"),
        SETUP.replace("setup(name", "setup = other\nsetup(name"),
        SETUP.replace("setup(name", "if enabled:\n setup(name"),
        SETUP.replace("setup(name", "setup(package_data={}, name"),
        SETUP.replace("['*.flf']", "patterns"),
        SETUP.replace("['*.flf']", "['*.py']"),
        SETUP.replace("['*.flf']", "['*.flf','**/*']"),
        SETUP.replace("from setuptools", "from another"),
        SETUP.replace("name='glyphs'", "name='other'"),
        SETUP.replace("'glyphs.art':", "'glyphs.art': [],'glyphs.art':"),
    ] {
        assert!(suffixes(&bad, "glyphs", "glyphs.art").is_none(), "{bad}");
    }
}
#[test]
fn no_mixed_roots_or_undeclared_graph_growth() {
    let root = Root::new("sdist-root");
    tree(&root);
    let other = Root::new("sdist-other");
    tree(&other);
    fs::remove_file(root.join("glyphs.egg-info/SOURCES.txt")).unwrap();
    let mut sess = Session::default();
    sess.default_source_state.aot_request = true;
    let (program, _, p) = crate::compile_linked(
        &mut sess,
        &root.join("entry.py"),
        std::slice::from_ref(&*other),
        true,
        None,
    )
    .unwrap();
    assert!(p.is_none());
    assert_eq!(program.modules.len(), 2);
    fs::write(root.join("glyphs.egg-info/SOURCES.txt"), INDEX).unwrap();
    fs::write(root.join("glyphs/art/__init__.py"), "run = 1\n").unwrap();
    assert!(plan(&root).unwrap().is_none());
}
#[test]
fn rejects_bad_inventory_and_changed_evidence() {
    let root = Root::new("sdist-bad");
    tree(&root);
    let index = root.join("glyphs.egg-info/SOURCES.txt");
    for extra in [
        "../secret.flf",
        "glyphs/art/../secret.flf",
        "glyphs/art/sub/x.flf",
        FILE,
        "glyphs/art/absent.flf",
    ] {
        fs::write(&index, format!("{INDEX}{extra}\n")).unwrap();
        assert!(plan(&root).is_err(), "{extra}");
    }
    fs::write(&index, INDEX).unwrap();
    let p = plan(&root).unwrap().unwrap();
    fs::write(&index, INDEX.replace(FILE, "glyphs/art/not-exported.flf")).unwrap();
    assert!(p.stage(&root).is_err());
}
#[test]
fn refuses_links_executables_and_forged_contents_even_after_selection() {
    for mode in ["hard", "symbolic", "exec", "script", "binary"] {
        let root = Root::new("sdist-link");
        tree(&root);
        let p = plan(&root).unwrap().unwrap();
        let font = root.join(FILE);
        match mode {
            "hard" => fs::hard_link(&font, root.join("alias")).unwrap(),
            "symbolic" => {
                fs::rename(&font, root.join("real")).unwrap();
                symlink(root.join("real"), &font).unwrap();
            }
            "exec" => fs::set_permissions(&font, fs::Permissions::from_mode(0o755)).unwrap(),
            "script" => fs::write(&font, "#!/bin/sh\nexit 0\n").unwrap(),
            _ => fs::write(&font, format!("{FONT}\0")).unwrap(),
        }
        assert!(p.stage(&root).is_err(), "{mode}");
    }
}

#[test]
fn cap_is_checked_on_declared_inventory_without_walking_package() {
    let allowed = BTreeSet::from([".flf".to_owned()]);
    let mut payload = INDEX.to_owned();
    for n in 1..1024 {
        payload.push_str(&format!("glyphs/art/font-{n}.flf\n"));
    }
    assert_eq!(
        exported(&payload, "glyphs", "art", &allowed).unwrap().len(),
        1024
    );
    payload.push_str("glyphs/art/extra.flf\n");
    assert!(exported(&payload, "glyphs", "art", &allowed).is_err());
}

#[test]
fn provider_jit_and_disabled_policies_never_inherit_sdist_authority() {
    let root = Root::new("sdist-closed");
    tree(&root);
    // 缺文件会使新域拒绝，旧路径不得调用这一域。
    fs::remove_file(root.join(FILE)).unwrap();
    assert!(plan(&root).is_err());
    let mut jit = Session::default();
    let (linked, _, p) =
        crate::compile_linked(&mut jit, &root.join("entry.py"), &[], false, None).unwrap();
    assert_eq!(linked.modules.len(), 3);
    assert!(p.is_none());
    let mut provider = Session {
        cpython_provider: Some(root.join("not-prepared")),
        ..Default::default()
    };
    assert!(compile(&root, &mut provider, None).unwrap().is_none());
    let mut disabled = Session {
        module_environment_policy: crate::ModuleEnvironmentPolicy::ExplicitOnly,
        ..Default::default()
    };
    assert!(compile(&root, &mut disabled, None).unwrap().is_none());
}

#[test]
fn no_mismatched_owner_or_replaced_manifest_and_no_source_as_data() {
    for (file, contents) in [
        ("glyphs.egg-info/top_level.txt", "other\n"),
        ("glyphs.egg-info/PKG-INFO", "Name: other\n"),
        ("glyphs.egg-info/PKG-INFO", "Name: glyphs\nName: other\n"),
        (
            "glyphs.egg-info/SOURCES.txt",
            "setup.py\nglyphs/art/print.flf\n",
        ),
    ] {
        let root = Root::new("sdist-replaced");
        tree(&root);
        fs::write(root.join(file), contents).unwrap();
        assert!(plan(&root).is_err());
    }
    let root = Root::new("sdist-removed");
    tree(&root);
    let p = plan(&root).unwrap().unwrap();
    fs::remove_file(root.join(FILE)).unwrap();
    assert!(p.stage(&root).is_err());
    fs::hard_link(root.join("entry.py"), root.join(FILE)).unwrap();
    assert!(plan(&root).is_err());
}
