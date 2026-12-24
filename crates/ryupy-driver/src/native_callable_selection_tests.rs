//! 实际源图、优化前依赖及链接字段的冻结收据；无直接依赖或实例/声明域外不授予。
use super::*;

const SUBJECT: &str = "def stable(x: int) -> int:\n return x + 1\ndef inside(x: int) -> int:\n return stable(x)\ndef dynamic(x):\n return ('old', x)\ndef inside_dynamic(x):\n return dynamic(x)\ndef solo(x):\n return x\ndef defaulted(x, extra=2):\n return (x, extra)\ndef omitted(x):\n return defaulted(x)\ndef pause_target(x):\n return x\ndef paused():\n yield pause_target((yield 'need'))\n";

fn linked(subject: &str, selected: bool) -> ryupy_mir::LinkedProgram {
    let root = test_temp::Root::new("frozen-callables");
    std::fs::write(root.join("subject.py"), subject).unwrap();
    std::fs::write(
        root.join("entry.py"),
        "import subject\nprint(subject.inside(5))\n",
    )
    .unwrap();
    let mut sess = Session {
        native_frozen_callables: selected,
        ..Default::default()
    };
    compile_linked(&mut sess, &root.join("entry.py"), &[], false, None)
        .unwrap_or_else(|e| panic!("{e}: {}", sess.render_diagnostics(false)))
        .0
}

fn receipts(program: &ryupy_mir::LinkedProgram) -> Vec<&str> {
    program
        .modules
        .iter()
        .flat_map(|(_, m)| m.exports.iter())
        .filter(|e| e.frozen_callable.is_some())
        .map(|e| e.name.as_str())
        .collect()
}

#[test]
fn actual_unguarded_complete_direct_edges_only() {
    assert!(receipts(&linked(SUBJECT, false)).is_empty());
    let program = linked(SUBJECT, true);
    let mut keys = receipts(&program);
    keys.sort_unstable();
    assert_eq!(keys, ["dynamic", "stable"]);
    ryupy_mir::validate::validate_linked_exports(&program).unwrap();
    // 初始声明之外的真实用户代码/外部可见发布不属于本层。
    let with_effect = format!("{SUBJECT}\nprint('initialization side effect')\n");
    assert!(receipts(&linked(&with_effect, true)).is_empty());
}

#[test]
fn receipt_cannot_name_another_actual_function_or_export_slot() {
    let mut program = linked(SUBJECT, true);
    let (_, module) = program
        .modules
        .iter_mut()
        .find(|(_, m)| m.name == "subject")
        .unwrap();
    let second = module
        .exports
        .iter()
        .find(|e| e.name == "dynamic")
        .unwrap()
        .frozen_callable
        .clone();
    let first = module
        .exports
        .iter_mut()
        .find(|e| e.name == "stable")
        .unwrap();
    first.frozen_callable = second;
    assert!(
        ryupy_mir::validate::validate_linked_exports(&program)
            .unwrap_err()
            .iter()
            .any(|e| e.contains("冻结函数"))
    );
}

#[test]
fn actual_known_writes_demote_only_the_real_direct_dependency() {
    let root = test_temp::Root::new("mutable-callables");
    std::fs::write(root.join("subject.py"), SUBJECT).unwrap();
    std::fs::write(root.join("entry.py"),
        "import subject as m\nfrom subject import stable as original\napply=setattr\ndef replacement(x):\n return 'new'\napply(m,'stable',replacement)\nprint(m.inside(5),original(5))\n"
    ).unwrap();
    let mut sess = Session {
        native_mutable_callables: true,
        ..Default::default()
    };
    let program = compile_linked(&mut sess, &root.join("entry.py"), &[], false, None)
        .unwrap_or_else(|e| panic!("{e}: {}", sess.render_diagnostics(false)))
        .0;
    let module = program
        .modules
        .iter()
        .find(|(_, m)| m.name == "subject")
        .unwrap()
        .1;
    let mode = |name: &str| {
        module
            .exports
            .iter()
            .find(|e| e.name == name)
            .unwrap()
            .frozen_callable
            .as_ref()
            .map(|b| b.is_frozen())
    };
    assert_eq!(mode("stable"), Some(false));
    assert_eq!(mode("dynamic"), Some(true));
    assert_eq!(mode("defaulted"), None);
    assert_eq!(mode("pause_target"), None);
    assert_eq!(mode("solo"), None);
    for name in ["stable", "inside"] {
        let binding = module
            .exports
            .iter()
            .find(|e| e.name == name)
            .unwrap()
            .value;
        let f = program
            .functions
            .iter()
            .find(|(_, f)| f.function_global == Some(binding))
            .unwrap()
            .1;
        assert_eq!(f.ret, ryupy_mir::MirType::Dynamic);
    }
    ryupy_mir::validate::validate_linked_exports(&program).unwrap();
}
