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

// 实际compiler产物的变形：每次从真实链接槽/调用边定位，而非构造伪收据。
fn mutable_witness_fixture(extra: &str) -> (ryupy_mir::LinkedProgram, ryupy_mir::FnId) {
    let root = test_temp::Root::new("mutable-witness");
    std::fs::write(root.join("subject.py"), format!("{SUBJECT}\n{extra}")).unwrap();
    std::fs::write(root.join("entry.py"),"import subject\ndef replacement(x):\n return 'new'\nsubject.stable=replacement\nprint(subject.inside(5))\n").unwrap();
    let mut sess = Session {
        native_mutable_callables: true,
        ..Default::default()
    };
    let program = compile_linked(&mut sess, &root.join("entry.py"), &[], false, None)
        .unwrap_or_else(|e| panic!("{e}: {}", sess.render_diagnostics(false)))
        .0;
    ryupy_mir::validate::validate_linked_exports(&program).unwrap();
    let target = export_function(&program, "stable");
    (program, target)
}
fn export_function(program: &ryupy_mir::LinkedProgram, name: &str) -> ryupy_mir::FnId {
    let module = program
        .modules
        .iter()
        .find(|(_, m)| m.name == "subject")
        .unwrap()
        .1;
    let field = module
        .exports
        .iter()
        .find(|e| e.name == name)
        .unwrap()
        .value;
    program
        .functions
        .iter()
        .find(|(_, f)| f.function_global == Some(field))
        .unwrap()
        .0
}
fn actual_branch(
    program: &ryupy_mir::LinkedProgram,
    caller: ryupy_mir::FnId,
    target: ryupy_mir::FnId,
) -> (ryupy_mir::BlockId, ryupy_mir::BlockId, ryupy_mir::Statement) {
    use ryupy_mir::{Callee, Rvalue, Statement, Terminator};
    let body = &program.functions[caller].body;
    body.blocks
        .iter()
        .find_map(|(_, block)| {
            let Terminator::Branch { then_, else_, .. } = block.terminator else {
                return None;
            };
            let stmt = body.blocks[then_].stmts.iter().find(|s| {
                matches!(s,
            Statement::Assign{value:Rvalue::Call{callee:Callee::Fn(id),..},..} if *id==target)
            })?;
            Some((then_, else_, stmt.clone()))
        })
        .expect("实际guard双臂")
}

#[test]
fn actual_linked_public_mutation_coverage() {
    use ryupy_mir::{Callee, Operand, Rvalue, Statement};
    let (mut program, target) = mutable_witness_fixture("");
    let caller = export_function(&program, "inside");
    let (fast, slow, stmt) = actual_branch(&program, caller, target);
    // 保留原合法guard，仅在实际假臂增加一条裸直调，参数与owner本身已经求值。
    program.functions[caller].body.blocks[slow].stmts.push(stmt);
    let extra = ryupy_mir::validate::validate_linked_exports(&program);
    println!("ACTUAL_MUTATION_EXTRA_RAW {extra:?}");
    program.functions[caller].body.blocks[slow]
        .stmts
        .pop()
        .unwrap();
    // 另一实际原函数、合法动态形参和实际原身份字段；没有本层guard。
    let outsider = export_function(&program, "solo");
    let original = program.functions[target]
        .dynamic_origin
        .unwrap()
        .source_global
        .unwrap();
    let entry = program.functions[outsider].body.entry;
    let arg = program.functions[outsider].params[0];
    program.functions[outsider].body.blocks[entry]
        .stmts
        .push(Statement::Eval(Rvalue::Call {
            callee: Callee::Fn(target),
            args: vec![Operand::Local(arg), Operand::Global(original)],
        }));
    let other = ryupy_mir::validate::validate_linked_exports(&program);
    println!("ACTUAL_MUTATION_OTHER_CALLER_RAW {other:?}");
    program.functions[outsider].body.blocks[entry]
        .stmts
        .pop()
        .unwrap();
    // 原分支仍在，但真实入口直接进入原快臂；隐含入口边不能由显式incoming计数遗漏。
    let original_entry = program.functions[caller].body.entry;
    program.functions[caller].body.entry = fast;
    let entry = ryupy_mir::validate::validate_linked_exports(&program);
    println!("ACTUAL_MUTATION_ENTRY_RAW {entry:?}");
    program.functions[caller].body.entry = original_entry;
    ryupy_mir::validate::validate_linked_exports(&program).unwrap();
    for result in [extra, other, entry] {
        assert!(
            result.unwrap_err().iter().any(|e| e.contains("冻结函数")),
            "实际公开字段收据必须拒绝该变形"
        );
    }
}
#[test]
fn actual_exception_path_does_not_acquire_public_guard() {
    use ryupy_mir::Terminator;
    let (mut program, target) = mutable_witness_fixture(
        "def guarded(x):\n try:\n  return stable(x)\n except ValueError:\n  return -1\n",
    );
    let caller = export_function(&program, "guarded");
    let (fast, _, _) = actual_branch(&program, caller, target);
    let handler = program.functions[caller].body.regions[0].handler;
    program.functions[caller].body.blocks[handler].terminator = Terminator::Goto(fast);
    let result = ryupy_mir::validate::validate_linked_exports(&program);
    println!("ACTUAL_MUTATION_EH_RAW {result:?}");
    assert!(
        result.unwrap_err().iter().any(|e| e.contains("冻结函数")),
        "实际异常旁路不得通过"
    );
}
