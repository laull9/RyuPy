//! 从实际 HIR 走到最终链接；相同的 CLR 签名不能替代真实基值和定义环境。
use super::{Session, compile_linked};
use ryupy_mir::validate::validate_linked_exports;
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};

fn operation(stmt: &Statement) -> Option<RuntimeFn> {
    let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = stmt else {
        return None;
    };
    match v {
        Rvalue::Call { callee: Callee::Runtime(op), .. } => Some(*op),
        _ => None,
    }
}

#[test]
fn instance_record_requires_the_actual_factory_edges_and_active_package() {
    let tree = crate::test_temp::Root::new("record");
    let pkg = tree.join("records");
    std::fs::create_dir(&pkg).unwrap();
    let entry = tree.join("main.py");
    std::fs::write(&entry, "import records\nprint(records.Pair)\n").unwrap();
    std::fs::write(
        pkg.join("__init__.py"),
        "from typing import NamedTuple as Factory\nclass Pair(Factory):\n z: str\n a: int\n",
    )
    .unwrap();
    let mut session = Session {
        instance_modules: vec!["records".into()],
        experimental_package_globals: true,
        ..Default::default()
    };
    let (mut p, _, _) = compile_linked(&mut session, &entry, &[], false, None)
        .unwrap_or_else(|e| panic!("{e:#}: {}", session.render_diagnostics(false)));
    validate_linked_exports(&p).unwrap();
    let init = p.modules.iter().find(|(_, m)| m.name == "records").unwrap().1.init;
    let state = p.functions[init].module_state.unwrap();
    let (block, prepare) = p.functions[init].body.blocks.iter().find_map(|(id, b)| {
        b.stmts.iter().position(|s| operation(s) == Some(RuntimeFn::InstanceRecordPrepare))
            .map(|i| (id, i))
    }).unwrap();
    let original = p.functions[init].body.blocks[block].stmts.clone();
    let position = |op| original.iter().position(|s| operation(s) == Some(op)).unwrap();
    let import = position(RuntimeFn::ImportAttr);
    let finish = position(RuntimeFn::LexicalClassFinish);
    assert!(import < prepare && prepare < finish);
    assert_eq!(operation(&original[finish + 1]), Some(RuntimeFn::InstanceStoreName));
    let value = |index: usize| match &original[index] {
        Statement::Assign { dest, .. } => Operand::Local(*dest),
        _ => panic!("实际产物没有临时槽"),
    };
    for case in 0..8 {
        let mut forged = original.clone();
        let Statement::Assign { value: Rvalue::Call { callee, args }, .. } = &mut forged[prepare]
        else { panic!() };
        match case {
            0 => args[2] = Operand::Local(state),
            1 => args[3] = value(import),
            2 => args[1] = Operand::Const(Constant::Str("other.Pair".into())),
            3 => *callee = Callee::Runtime(RuntimeFn::LexicalNamedTuplePrepare),
            4 => forged[prepare - 3] = Statement::Line(1),
            5 => {
                let Statement::Assign { value: Rvalue::Call { args, .. }, .. } = &mut forged[import]
                else { panic!() };
                args[1] = Operand::Const(Constant::Str("Other".into()));
            }
            6 => {
                let Statement::Assign { value: Rvalue::Call { args, .. }, .. } = &mut forged[prepare - 1]
                else { panic!() };
                args[1] = Operand::Const(Constant::Str("Other".into()));
            }
            _ => {
                let Statement::Eval(Rvalue::Call { args, .. }) = &mut forged[import + 1]
                else { panic!() };
                args[2] = Operand::Local(state);
            }
        }
        p.functions[init].body.blocks[block].stmts = forged;
        assert!(validate_linked_exports(&p).is_err(), "改写 {case} 未拒绝");
    }
    p.functions[init].body.blocks[block].stmts = original;
    validate_linked_exports(&p).unwrap();
    for name in ["typing", "records"] {
        p.candidate_modules.push(name.into());
        assert!(validate_linked_exports(&p).is_err());
        p.candidate_modules.pop();
    }
    p.external_provider = Some("other.json".into());
    assert!(validate_linked_exports(&p).is_err());
    p.external_provider = None;
    validate_linked_exports(&p).unwrap();
}
