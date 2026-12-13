//! 真实解析器和链接路径的闭图负例，另见独立迁移测试。
#![cfg(target_os = "linux")]
use super::*;
use crate::{compile_linked_locations, modules, test_temp::Root};
use std::fs;

struct Fixture(Root);

impl Fixture {
    fn new() -> Self {
        let root = Root::new("package-aot");
        fs::create_dir(root.join("ledger")).unwrap();
        fs::write(
            root.join("main.py"),
            "import ledger\nprint(ledger.total(7))\n",
        )
        .unwrap();
        fs::write(
            root.join("ledger/__init__.py"),
            "from . import data\nrate = data.value\ndef total(count):\n    return rate * count\n",
        )
        .unwrap();
        fs::write(root.join("ledger/data.py"), "value = 3\n").unwrap();
        let fixture = Self(root);
        fixture.declare(&["ledger", "ledger.data"]);
        fixture
    }

    fn declare(&self, names: &[&str]) {
        let modules: Vec<_> = names
            .iter()
            .map(|n| serde_json::json!({"module": n, "files": []}))
            .collect();
        fs::write(
            self.0.join("resources.json"),
            serde_json::json!({"schema_version": 1, "modules": modules}).to_string(),
        )
        .unwrap();
    }

    fn compile(&self, s: &mut Session) -> Result<ryupy_mir::LinkedProgram> {
        compile_linked_locations(
            s,
            &self.0.join("main.py"),
            &[],
            true,
            Some(&self.0.join("resources.json")),
            true,
        )
        .map(|p| p.0)
    }

    fn rejects(&self, mut s: Session) {
        assert!(self.compile(&mut s).is_err());
        assert!(s.module_environment_report.is_empty());
    }
}

fn session() -> Session {
    Session {
        native_aot_package: true,
        instance_modules: vec!["ledger".into()],
        module_environment_policy: ModuleEnvironmentPolicy::ExplicitOnly,
        ..Default::default()
    }
}

#[test]
fn explicit_package_linked_ownership() {
    let f = Fixture::new();
    let mut s = session();
    let p = f
        .compile(&mut s)
        .unwrap_or_else(|e| panic!("{e:#} {}", s.render_diagnostics(false)));
    assert_eq!(p.modules.iter().count(), 3);
    for (_, m) in p.modules.iter() {
        assert_eq!(m.instance_capabilities.package_globals, m.name == "ledger");
        let suffix = match m.name.as_str() {
            "ledger" => {
                assert!(m.is_package);
                assert_eq!(m.execution, ryupy_mir::ModuleExecutionKind::InstanceGlobals);
                assert!(p.functions[m.init].module_state.is_some());
                "ledger/__init__.py"
            }
            "ledger.data" => "ledger/data.py",
            "__main__" => {
                assert_eq!(m.location, ModuleLocation::LegacyDiagnostic);
                continue;
            }
            _ => panic!("未声明来源"),
        };
        assert_eq!(
            m.location,
            ModuleLocation::ExecutableRelative(format!("{PREFIX}modules/{suffix}"))
        );
    }
}

#[test]
fn explicit_package_missing_false_and_dynamic_edges() {
    for extra in [
        "from . import missing",
        "from . import *",
        "from .. import data",
        "from . import data as __getattr__",
        "if 0:\n    import unknown",
        "exec('pass')",
        "f = __import__",
        "def __getattr__(name):\n    return 1",
        "class C: pass",
        "f = lambda: 1",
        "globals()",
        "import os",
    ] {
        let f = Fixture::new();
        let path = f.0.join("ledger/__init__.py");
        let current = fs::read_to_string(&path).unwrap();
        fs::write(path, format!("{current}\n{extra}\n")).unwrap();
        f.rejects(session());
    }
    for names in [
        &["ledger"][..],
        &["ledger.data"][..],
        &["ledger", "ledger.false"][..],
    ] {
        let f = Fixture::new();
        f.declare(names);
        f.rejects(session());
    }
    let f = Fixture::new();
    fs::remove_file(f.0.join("ledger/data.py")).unwrap();
    f.rejects(session());
}

#[test]
fn explicit_package_old_paths_stay_closed() {
    let f = Fixture::new();
    for s in [
        Session {
            native_aot_package: false,
            ..session()
        },
        Session {
            experimental_package_globals: true,
            ..session()
        },
        Session {
            experimental_package_globals: true,
            native_aot_package: false,
            ..session()
        },
        Session {
            detached_onefile: true,
            ..session()
        },
        Session {
            fixed_binding_build: true,
            ..session()
        },
        Session {
            instance_direct_globals: true,
            ..session()
        },
        Session {
            module_environment_policy: ModuleEnvironmentPolicy::CatalogOnly,
            ..session()
        },
        Session {
            instance_modules: vec!["ledger.data".into()],
            ..session()
        },
    ] {
        f.rejects(s);
    }
}

#[test]
fn explicit_package_location_swap_and_soft_source() {
    let f = Fixture::new();
    let mut s = session();
    let (mut g, e) = modules::load_build_graph(&mut s, &f.0.join("main.py"), &[], false).unwrap();
    let mut p = ResourcePlan::read(&f.0.join("resources.json"), &g).unwrap();
    let v = freeze(&s, &g, e, Some(&p)).unwrap();
    let i = g.iter().position(|m| m.name == "ledger").unwrap();
    for loc in [
        ModuleLocation::LegacyDiagnostic,
        ModuleLocation::SourceAbsolute("/tmp/ledger/__init__.py".into()),
        ModuleLocation::ExecutableRelative(format!("{PREFIX}modules/ledger/data.py")),
    ] {
        assert!(!v.matches(i, &g[i], &loc));
    }
    g[i].candidate = true;
    assert!(freeze(&s, &g, e, Some(&p)).is_err());
    g[i].candidate = false;
    g[i].hard = false;
    assert!(freeze(&s, &g, e, Some(&p)).is_err());
    g[i].hard = true;
    g[i].package.clear();
    assert!(freeze(&s, &g, e, Some(&p)).is_err());
    g[i].package = "ledger".into();
    p.source_bytes[i].push(0);
    assert!(freeze(&s, &g, e, Some(&p)).is_err());
    p.source_bytes[i].pop();
    p.locations[0].module_name = "ledger.data".into();
    assert!(freeze(&s, &g, e, Some(&p)).is_err());
}

#[test]
fn explicit_package_link_controls() {
    for mode in ["hard", "soft", "dir"] {
        let f = Fixture::new();
        let other = Root::new("foreign-aot");
        let old = f.0.join("ledger/data.py");
        let new = other.join("data.py");
        match mode {
            "hard" => fs::hard_link(&old, &new).unwrap(),
            "soft" => {
                fs::rename(&old, &new).unwrap();
                std::os::unix::fs::symlink(&new, &old).unwrap();
            }
            _ => {
                fs::rename(f.0.join("ledger"), other.join("ledger")).unwrap();
                std::os::unix::fs::symlink(other.join("ledger"), f.0.join("ledger")).unwrap();
            }
        }
        f.rejects(session());
    }
}
