//! 默认发行策略的来源边界：认证源码自动接入，用户源码和动态发现仍保留独立策略。
use super::*;
use ryupy_mir::ModuleExecutionKind;

#[test]
fn catalog_only_static_source_uses_authenticated_instance_environment() {
    let tree = Tree::new();
    tree.write(
        "entry.py",
        "import colorsys\nprint(colorsys.rgb_to_yiq(1.0, 0.0, 0.0))\n",
    );
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let linked = tree.compile(&mut session).unwrap();
    let module = linked
        .modules
        .iter()
        .find(|(_, module)| module.name == "colorsys")
        .unwrap()
        .1;
    assert_eq!(module.execution, ModuleExecutionKind::InstanceGlobals);
    assert_eq!(
        module.environment_reason,
        "compiler-catalog-authenticated-source"
    );
    let row = session
        .module_environment_report
        .iter()
        .find(|row| row.module == "colorsys")
        .unwrap();
    assert!(row.catalog_authenticated && row.hard && row.compiled);
    assert!(default_aot::eligible(&session, true, false));
    session.module_environment_policy = ModuleEnvironmentPolicy::ExplicitOnly;
    assert!(!optional_sources::enabled(&session, false));
    assert!(!default_aot::eligible(&session, true, false));
}

#[test]
fn catalog_only_user_source_keeps_legacy_and_explicit_override() {
    let tree = Tree::new();
    tree.write("ordinary.py", "def value():\n    return 7\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let mut source = modules::load_single(&mut session, &tree.0.join("ordinary.py")).unwrap();
    source.name = "ordinary".into();
    source.kind = modules::SourceKind::ModuleFile;
    let plan = module_environments::plan(&session, &source, false);
    assert!(!plan.instance_globals());
    assert_eq!(plan.reason, "policy-disabled");
    session.instance_modules.push("ordinary".into());
    let explicit = module_environments::plan(&session, &source, false);
    assert!(explicit.instance_globals());
    assert!(!explicit.automatic);
}

#[test]
fn catalog_only_dynamic_hint_does_not_materialize_catalog_or_user_module() {
    let tree = Tree::new();
    tree.write("entry.py", "import importlib.util as util\nif False:\n    util.find_spec('colorsys')\n    util.find_spec('unexecuted')\nprint('entry')\n");
    tree.write("unexecuted.py", "raise RuntimeError('不得发现')\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let linked = tree.compile(&mut session).unwrap();
    for name in ["colorsys", "unexecuted"] {
        assert!(!linked.modules.iter().any(|(_, module)| module.name == name));
        assert!(!session.default_source_state.plan.roots.contains(name));
    }
}

#[test]
fn catalog_only_same_name_same_bytes_cannot_acquire_catalog_capabilities() {
    let tree = Tree::new();
    let (path, _, _) = source_catalog::resolve(&tree.0.join("catalog"), "colorsys")
        .unwrap()
        .unwrap();
    tree.write("colorsys.py", &std::fs::read_to_string(path).unwrap());
    tree.write("entry.py", "import colorsys\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let mut source = modules::load_single(&mut session, &tree.0.join("colorsys.py")).unwrap();
    source.name = "colorsys".into();
    source.kind = modules::SourceKind::ModuleFile;
    assert!(source.catalog.is_none());
    let plan = module_environments::plan(&session, &source, false);
    assert!(!plan.instance_globals());
    assert_eq!(plan.capabilities, Default::default());
    assert_eq!(plan.reason, "policy-disabled");
}

#[test]
fn catalog_only_direct_finder_stages_verified_sources_not_local_hints() {
    let tree = Tree::new();
    tree.write("entry.py", "from importlib.util import find_spec as lookup\nspec = lookup(name='html.parser')\nlookup('user')\nlookup('queue')\n");
    tree.write("user.py", "raise RuntimeError('not a catalog member')\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    tree.compile(&mut session).unwrap();
    let rows = &session.module_environment_report;
    for name in ["html", "html.parser", "html.entities", "_markupbase"] {
        let row = rows.iter().find(|row| row.module == name).unwrap();
        assert!(row.catalog_authenticated && row.candidate && !row.hard && row.compiled);
    }
    for name in ["user", "queue"] {
        assert!(!rows.iter().any(|row| row.module == name));
    }
}

#[test]
fn catalog_only_finder_honours_shadowing_and_dead_branches() {
    let tree = Tree::new();
    tree.write("entry.py", "import importlib.util as u\nu.find_spec('html.parser')\nu.find_spec('colorsys')\nif False:\n    u.find_spec('_markupbase')\n");
    tree.write("html/__init__.py", "pass\n");
    tree.write("colorsys.py", "pass\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    tree.compile(&mut session).unwrap();
    assert!(session.default_source_state.plan.roots.is_empty());
}

#[test]
fn catalog_only_literal_group_retains_snapshot_hash_and_legacy_abi() {
    if !distribution_metadata::supports_automatic() {
        return;
    }
    let tree = Tree::new();
    tree.write("entry.py", "from importlib import metadata as md\ndef discover():\n    return md.entry_points(group='plugins')\nif False:\n    md.entry_points(group='other')\n");
    tree.write("chosen.py", "def plugin():\n    return 1\n");
    tree.write("other.py", "raise RuntimeError('not chosen')\n");
    tree.write("Demo.egg-info/PKG-INFO", "Name: Demo\nVersion: 1\n");
    tree.write(
        "Demo.egg-info/entry_points.txt",
        "[plugins]\nmain = chosen:plugin\n[other]\nunused = other:plugin\n",
    );
    tree.write("Demo.egg-info/check", "abc");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let linked = tree.compile(&mut session).unwrap();
    let chosen = linked
        .modules
        .iter()
        .find(|(_, m)| m.name == "chosen")
        .unwrap();
    assert_eq!(chosen.1.execution, ModuleExecutionKind::LegacySingleton);
    assert!(!linked.modules.iter().any(|(_, m)| m.name == "other"));
    let report = session.distribution_metadata_report.as_ref().unwrap();
    let files = report["distributions"][0]["files"].as_array().unwrap();
    let file = files.iter().find(|f| f["path"] == "check").unwrap();
    assert_eq!(
        file["sha256"],
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    );
    assert_eq!(report["payload_sha256"].as_str().unwrap().len(), 64);
}

#[test]
fn catalog_only_rejects_ambiguous_or_missing_bindings() {
    let negatives = [
        "u.find_spec('html.parser')\nimport importlib.util as u",
        "if False:\n    import importlib.util as u\nu.find_spec('html.parser')",
        "def nested():\n    import importlib.util as u\nu.find_spec('html.parser')",
        "import importlib.util as u\nu = other\nu.find_spec('html.parser')",
        "import importlib.util as u\nu.find_spec = other\nu.find_spec('html.parser')",
        "import importlib.util as u\nimport other as u\nu.find_spec('colorsys')",
        "import importlib.metadata as md\ndef f(md):\n    return md.entry_points(group='g')",
        "from importlib import metadata as md\ndef f():\n    md = other\n    return md.entry_points(group='g')",
        "from importlib import metadata as md\ndef f():\n    import other as md\n    return md.entry_points(group='g')",
        "def f():\n    from importlib import metadata as md\ndef g():\n    return md.entry_points(group='g')",
        "def f():\n    if False:\n        from importlib import metadata as md\n    return md.entry_points(group='g')",
        "def f():\n    return md.entry_points(group='g')\nfrom importlib import metadata as md",
        "from importlib import metadata as md\ndef f():\n    return md.entry_points(group='g')\nmd = other",
        "from importlib import metadata as md\nmd.entry_points(group=name)",
        "from importlib import metadata as md\nmd.entry_points(group='g', **kwargs)",
        "from .importlib import metadata as md\nmd.entry_points(group='g')",
        "import sys\ndef f():\n    if sys.version_info >= (3, 13):\n        from importlib import metadata as md\n    return md.entry_points(group='g')",
        "import sys\nsys = other\ndef f():\n    if sys.version_info >= (3, 10):\n        from importlib import metadata as md\n    return md.entry_points(group='g')",
    ];
    for text in negatives {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("test.py", text);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, text);
        assert!(diagnostics.is_empty(), "{text}");
        let hints = module_hints::catalog(&parsed);
        assert!(
            hints.modules.is_empty() && hints.groups.is_empty(),
            "{text}"
        );
    }
}

#[test]
fn catalog_only_does_not_scan_for_local_importlib_or_unrelated_distribution() {
    for shadow in [true, false] {
        let tree = Tree::new();
        tree.write("Demo.egg-info/PKG-INFO", "Name: Demo\nVersion: 1\n");
        tree.write(
            "Demo.egg-info/entry_points.txt",
            "[plugins]\nmain = extra:run\n",
        );
        tree.write("extra.py", "def run():\n    return 1\n");
        if shadow {
            tree.write("importlib/__init__.py", "pass\n");
            tree.write(
                "importlib/metadata.py",
                "def entry_points(group):\n    return []\n",
            );
            tree.write(
                "entry.py",
                "from importlib import metadata as md\nmd.entry_points(group='plugins')\n",
            );
        } else {
            tree.write("provider.py", "def entry_points(group):\n    return []\n");
            tree.write(
                "entry.py",
                "import provider as md\nmd.entry_points(group='plugins')\n",
            );
        }
        let mut session = tree.session();
        session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
        let linked = tree.compile(&mut session).unwrap();
        assert!(linked.distribution_metadata.is_none());
        assert!(session.distribution_metadata_report.is_none());
        assert!(!linked.modules.iter().any(|(_, m)| m.name == "extra"));
    }
}

// 只证实普通 JIT 发射载荷；低层 compile 与落盘来源报告仍保留原始诊断来源。
#[cfg(target_os = "linux")]
#[test]
fn catalog_jit_deployment_anchors_require_same_plan_and_issued_candidates() {
    let tree = Tree::new();
    tree.write("entry.py", "import html.parser\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let mut linked = tree.compile(&mut session).unwrap();
    let plan = &session.default_source_state.plan;
    let original = linked.optional_sources.clone().unwrap();
    let candidates = std::mem::take(&mut linked.candidate_modules);
    assert!(plan.bind_jit_catalog(&mut linked).is_err());
    linked.candidate_modules = candidates;
    linked.optional_sources = Some("{}".into());
    assert!(plan.bind_jit_catalog(&mut linked).is_err());
    linked.optional_sources = Some(original.clone());
    plan.bind_jit_catalog(&mut linked).unwrap();
    let wire: serde_json::Value =
        serde_json::from_str(linked.optional_sources.as_ref().unwrap()).unwrap();
    assert_eq!(wire["schema_version"], 4);
    let old: serde_json::Value = serde_json::from_str(&original).unwrap();
    assert_eq!(wire["plan"], old);
    assert_eq!(plan.runtime_payload().unwrap(), Some(original));
    assert_eq!(wire["catalog"].as_object().unwrap().len(), 4);
    for (name, file) in [
        ("html", "html/__init__.py"),
        ("html.entities", "html/entities.py"),
        ("html.parser", "html/parser.py"),
        ("_markupbase", "_markupbase.py"),
    ] {
        let path = format!("compiler-sources/{}/{file}", source_catalog::VERSION);
        assert_eq!(wire["catalog"][name], path);
        let local = tree.0.join("out").join(path);
        assert_eq!(old["locations"][name]["path"], local.to_str().unwrap());
        tree.write(file, &std::fs::read_to_string(local).unwrap());
    }
    // 同次 session、同名同字节，现在都是用户文件，不能重用上一次的签发结果。
    let mut user = tree.compile(&mut session).unwrap();
    let before = user.optional_sources.clone();
    session
        .default_source_state
        .plan
        .bind_jit_catalog(&mut user)
        .unwrap();
    assert_eq!(before, user.optional_sources);
    assert!(
        session
            .module_environment_report
            .iter()
            .all(|r| !r.catalog_authenticated)
    );
}
