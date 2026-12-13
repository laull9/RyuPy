//! 通用模块字典profile的图/位置/注册合同；运行时真实D与C API现场由双独立产品门同次CP差分。
use super::*;

fn session(root: &Path) -> Session {
    use crate::cpython_provider::{ContainerTransfer, Plan, Source, version::PythonVersion};
    let mut sess = Session {
        experimental_stock_module_namespaces: true,
        cpython_provider: Some(root.join("frozen.json")),
        ..Default::default()
    };
    sess.cpython_provider_state.plan = Some(Plan {
        version: PythonVersion::new(3,12,13), root: root.into(),
        source: serde_json::from_value::<Source>(serde_json::json!({"project":"fixture", "build_id":"frozen", "source_url":"handwritten-fixture", "licenses":[]})).unwrap(),
        modules: vec!["math".into(), "ssl".into()], stdlib: Default::default(), declared: Default::default(), packages: Default::default(),
        container_transfer: ContainerTransfer::Proxy, payloads: vec![], delegation: Default::default(), bridge: root.into(), shim: root.join("shim"), _shim_build: None, dependency_report: serde_json::Value::Null,
    });
    sess
}
fn tree() -> crate::test_temp::Root {
    let root = crate::test_temp::Root::new("stock-module-namespaces");
    std::fs::create_dir(root.join("harbor")).unwrap();
    for (path, text) in [
        (
            "entry.py",
            "from harbor import state, calls\nprint(calls.read())\n",
        ),
        ("harbor/__init__.py", "marker = 13\n"),
        (
            "harbor/state.py",
            "value = 5\ndef expose():\n    return globals()\ndef read():\n    return value\n",
        ),
        (
            "harbor/calls.py",
            "from . import state\ndef read():\n    try:\n        return state.read()\n    except (ValueError, state.problem):\n        return 0\n",
        ),
    ] {
        std::fs::write(root.join(path), text).unwrap();
    }
    root
}

#[test]
fn whole_graph_uses_existing_instance_abi_and_stock_module_registration() {
    let root = tree();
    for aot in [false, true] {
        let mut sess = session(&root);
        let (mut linked, _, _) =
            compile_linked_locations(&mut sess, &root.join("entry.py"), &[], false, None, aot)
                .unwrap_or_else(|error| panic!("{error}: {}", sess.render_diagnostics(false)));
        assert_eq!(linked.modules.len(), 4);
        for (_, module) in linked.modules.iter() {
            assert_eq!(
                module.execution,
                ryupy_mir::ModuleExecutionKind::InstanceGlobals
            );
            assert!(module.instance_capabilities.provider_namespace);
            assert!(matches!(
                module.location,
                ryupy_mir::ModuleLocation::BundleRelative(_)
            ));
            assert_eq!(
                module.environment_reason,
                "experimental-stock-module-namespaces"
            );
        }
        assert!(
            linked
                .functions
                .iter()
                .all(|(_, f)| f.core != ryupy_mir::FunctionCore::StockThinStatic)
        );
        // 发现候选与执行资格分别记录；显式profile仍必须调用权威字典factory。
        linked.candidate_modules.extend(["harbor.calls".to_owned()]);
        let cil = ryupy_codegen_cil::dump_source_cil(
            &linked,
            &ryupy_codegen_cil::EmitOptions {
                assembly_name: "NamespaceContract".into(),
                entry_source_path: None,
            },
        )
        .unwrap();
        assert_eq!(
            cil.matches("PyModules.RegisterStockModuleSourceLocated")
                .count(),
            4,
            "{cil}"
        );
        assert!(!cil.contains("PyModules.RegisterStockEntrySourceLocated"));
        assert!(!cil.contains("PyModules.RegisterInstanceSourceLocated"));
        let audit = &sess
            .cpython_provider_state
            .plan
            .as_ref()
            .unwrap()
            .dependency_report["module_namespaces"];
        assert_eq!(audit["modules"].as_array().unwrap().len(), 4);
        assert!(
            sess.module_environment_report
                .iter()
                .all(|row| row.provider_namespace && row.compiled)
        );
    }
}

#[test]
fn profile_rejects_mixed_authority_and_unproven_source_before_hir() {
    let root = tree();
    for mode in 0..6 {
        let mut sess = session(&root);
        match mode {
            0 => sess.cpython_provider_state.plan = None,
            1 => sess.fixed_binding_build = true,
            2 => sess.cpython_entry = true,
            3 => sess.cpython_modules.push("harbor".into()),
            4 => sess.instance_modules.push("harbor.state".into()),
            5 => {
                sess.cpython_provider_state
                    .plan
                    .as_mut()
                    .unwrap()
                    .version
                    .micro += 1
            }
            _ => unreachable!(),
        }
        assert!(compile_linked(&mut sess, &root.join("entry.py"), &[], false, None).is_err());
        assert!(
            sess.render_diagnostics(false)
                .contains("provider模块字典profile要求")
        );
    }
    for source in [
        "async def read():\n    yield 1\n",
        "try:\n    pass\nexcept make_target():\n    pass\n",
        "type Alias = int\n",
    ] {
        std::fs::write(root.join("entry.py"), source).unwrap();
        let mut sess = session(&root);
        assert!(compile_linked(&mut sess, &root.join("entry.py"), &[], false, None).is_err());
        assert!(sess.module_environment_report.is_empty());
    }
    assert!(!Session::default().experimental_stock_module_namespaces);
}

fn guarded(root: &Path) -> Session {
    let mut sess = session(root);
    sess.cpython_provider = Some("auto".into());
    sess.require_cil_import_plan = true;
    let state = &mut sess.cpython_provider_state;
    let plan = state.plan.as_mut().unwrap();
    plan.modules = vec!["json".into(), "sys".into()];
    plan.stdlib = plan.modules.iter().cloned().collect();
    state.builtins = Some(crate::cil_import_plan::BuiltinInventory {
        version: [3, 12, 13],
        names: ["sys".to_owned()].into_iter().collect(),
    });
    sess
}

#[test]
fn static_import_plan_links_external_package_and_exact_builtin_in_both_layouts() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/cases/stock_module_namespaces/cil_import_plan");
    for aot in [false, true] {
        let mut sess = guarded(&root);
        let (linked, _, _) = compile_linked_locations(
            &mut sess,
            &root.join("entry.py"),
            &[root.join("external")],
            false,
            None,
            aot,
        )
        .unwrap_or_else(|error| panic!("{error}: {}", sess.render_diagnostics(false)));
        assert_eq!(linked.modules.iter().count(), 3);
        let audit = &sess
            .cpython_provider_state
            .plan
            .as_ref()
            .unwrap()
            .dependency_report["cil_import_plan"];
        assert_eq!(
            audit["source_modules"],
            serde_json::json!(["__main__", "ledger", "ledger.rollup"])
        );
        assert_eq!(audit["builtin_imports"], serde_json::json!(["sys"]));
        assert_eq!(audit["runtime_complete"], false);
        assert_eq!(
            serde_json::to_value(&sess.cpython_provider_state.runtime_policy).unwrap(),
            serde_json::json!({"schema": 1, "compiled_modules": ["__main__", "ledger", "ledger.rollup"], "builtin_interfaces": ["sys"]})
        );
    }
}

#[test]
fn static_import_plan_rejects_verified_but_unchecked_runtime_interface() {
    let root = tree();
    std::fs::write(root.join("entry.py"), "import time\n").unwrap();
    let mut sess = guarded(&root);
    let state = &mut sess.cpython_provider_state;
    let plan = state.plan.as_mut().unwrap();
    plan.modules.push("time".into());
    plan.stdlib.insert("time".into());
    state.builtins.as_mut().unwrap().names.insert("time".into());
    assert!(compile_linked(&mut sess, &root.join("entry.py"), &[], false, None).is_err());
    let message = sess.render_diagnostics(false);
    assert!(
        message.contains("__main__ → time：缺少运行时内建对象身份核验"),
        "{message}"
    );
    assert!(sess.cpython_provider_state.runtime_policy.is_none());
    assert!(sess.module_environment_report.is_empty());
}

#[test]
fn static_import_plan_rejects_unproven_nested_and_optional_edges_without_reporting_success() {
    let root = tree();
    for (source, target) in [
        ("import json\n", "json"),
        ("import sys.unverified\n", "sys.unverified"),
        ("from json import *\n", "*"),
        ("def later():\n    import absent\n", "absent"),
        (
            "try:\n    import missing\nexcept ImportError:\n    pass\n",
            "missing",
        ),
        ("load = __import__\n", "__import__"),
        ("eval('1')\n", "eval"),
        ("import json as alias\n", "json"),
        ("from builtins import __import__ as load\n", "__import__"),
        ("getattr(builtins, '__import__')('json')\n", "__import__"),
        ("importlib.import_module('pkg')\n", "import_module"),
        ("import absent.namespace\n", "absent.namespace"),
    ] {
        std::fs::write(root.join("harbor/state.py"), source).unwrap();
        let mut sess = guarded(&root);
        assert!(compile_linked(&mut sess, &root.join("entry.py"), &[], false, None).is_err());
        let message = sess.render_diagnostics(false);
        assert!(
            message.contains(&format!("harbor.state → {target}")),
            "{message}"
        );
        assert!(sess.module_environment_report.is_empty());
    }
}

#[test]
fn static_import_plan_rechecks_frozen_plan_and_rejects_forged_report() {
    let root = tree();
    for mode in 0..9 {
        let mut sess = guarded(&root);
        let state = &mut sess.cpython_provider_state;
        let p = state.plan.as_mut().unwrap();
        p.dependency_report = serde_json::json!({"builtin_imports": ["sys", "json"]});
        match mode {
            0 => sess.cpython_entry = true,
            1 => sess.cpython_modules.push("harbor".into()),
            2 => sess.cpython_dynamic_modules.push("plugin".into()),
            3 => p.delegation.local_modules.push("harbor".into()),
            4 => p.delegation.dynamic_modules.push("plugin".into()),
            5 => {
                p.packages.insert("plugin".into());
            }
            6 => p.modules.push("plugin".into()),
            7 => state.builtins = None,
            8 => state.builtins.as_mut().unwrap().version[2] += 1,
            _ => unreachable!(),
        }
        let error = compile_linked(&mut sess, &root.join("entry.py"), &[], false, None)
            .err()
            .unwrap();
        assert!(error.to_string().contains("静态导入门"), "{error}");
        assert!(sess.module_environment_report.is_empty());
    }
}

#[test]
fn static_import_plan_rejects_source_shadowing_exact_builtin_and_absent_namespace() {
    let root = tree();
    std::fs::create_dir(root.join("split")).unwrap();
    std::fs::write(root.join("split/child.py"), "value = 1\n").unwrap();
    std::fs::write(root.join("sys.py"), "value = 1\n").unwrap();
    for name in ["sys", "split.child"] {
        std::fs::write(root.join("entry.py"), format!("import {name}\n")).unwrap();
        let mut sess = guarded(&root);
        assert!(compile_linked(&mut sess, &root.join("entry.py"), &[], false, None).is_err());
        assert!(sess.render_diagnostics(false).contains(name));
        assert!(sess.module_environment_report.is_empty());
    }
    assert!(!Session::default().require_cil_import_plan);
}

#[test]
fn static_import_omit_preserves_linked_module_locations_and_schema() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/cases/stock_module_namespaces/cil_import_plan");
    let mut invalid = guarded(&root);
    invalid.omit_compiled_sources = true;
    invalid.require_cil_import_plan = false;
    assert!(crate::cil_import_plan::validate_request(&invalid).is_err());
    for aot in [false, true] {
        let mut sess = guarded(&root);
        sess.omit_compiled_sources = true;
        let (linked, _, _) = compile_linked_locations(
            &mut sess,
            &root.join("entry.py"),
            &[root.join("external")],
            false,
            None,
            aot,
        )
        .unwrap_or_else(|error| panic!("{error}: {}", sess.render_diagnostics(false)));
        let state = &sess.cpython_provider_state;
        let policy = state.runtime_policy.as_ref().unwrap();
        let anchors = policy.omitted_anchors.as_ref().unwrap();
        assert_eq!(anchors.len(), 3);
        assert_eq!(
            state
                .plan
                .as_ref()
                .unwrap()
                .delegation
                .compiled_sources
                .len(),
            3
        );
        assert_eq!(
            serde_json::to_value(policy).unwrap(),
            serde_json::json!({"schema":1,"compiled_modules":["__main__","ledger","ledger.rollup"],"builtin_interfaces":["sys"]})
        );
        for ((_, module), anchor) in linked.modules.iter().zip(anchors) {
            assert_eq!(
                module.location,
                ryupy_mir::ModuleLocation::BundleRelative(format!("python/{anchor}"))
            );
        }
    }
}
