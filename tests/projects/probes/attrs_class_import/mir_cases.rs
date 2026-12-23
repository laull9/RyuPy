#[cfg(feature = "class-import-trial")]
#[test]
fn class_import_trial_reads_module_before_class_store_and_publishes_last() {
    let mut program = compile("class C:\n    '中文'\n    import edge\n    receipt = edge\n");
    let mut imports = 0;
    for (_, block) in program.functions[program.entry].body.blocks.iter() {
        for (index, statement) in block.stmts.iter().enumerate() {
            let Statement::Assign {
                dest: imported,
                value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::ImportModule), args },
            } = statement else { continue };
            imports += 1;
            assert!(matches!(args.as_slice(), [Operand::Const(Constant::Str(m))] if m == "edge"));
            assert!(matches!(block.stmts[index - 1], Statement::Line(3)));
            let Statement::Eval(Rvalue::Call { callee: Callee::Runtime(RuntimeFn::SetAttr), args }) =
                &block.stmts[index + 1] else { panic!() };
            let [Operand::Local(cls), Operand::Const(Constant::Str(key)), Operand::Local(value)] =
                args.as_slice() else { panic!() };
            assert_eq!(key, "edge");
            assert_eq!(value, imported);
            let finish = block.stmts.iter().position(|stmt| matches!(stmt,
                Statement::Eval(Rvalue::Call {callee: Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass), args})
                    if args == &vec![Operand::Local(*cls)])).unwrap();
            let publish = block.stmts.iter().position(|stmt| matches!(stmt,
                Statement::SetGlobal {value: Operand::Local(local), ..} if local == cls)).unwrap();
            assert!(index + 1 < finish && finish < publish);
        }
    }
    assert_eq!(imports, 1);
    passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
    validate::validate(&program).unwrap();
}
