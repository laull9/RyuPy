#[cfg(feature = "strict-int-trial")]
#[test]
fn strict_int_trial_uses_guarded_deferred_publication() {
    let mut program = compile(
        "class N(int):\n    def __reduce__(self, f=type(None), a=()): return f, a\n",
    );
    let mut prepared = 0;
    for (_, block) in program.functions[program.entry].body.blocks.iter() {
        for (index, statement) in block.stmts.iter().enumerate() {
            let Statement::Assign {
                dest,
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::PrepareStrictIntClass),
                        args,
                    },
            } = statement
            else {
                continue;
            };
            prepared += 1;
            assert_eq!(args.len(), 2);
            assert!(matches!(&args[1], Operand::Array(bases) if bases.len() == 1));
            let finalized = block.stmts.iter().position(|statement| matches!(statement,
                Statement::Eval(Rvalue::Call {callee: Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass), args})
                if args == &vec![Operand::Local(*dest)])).unwrap();
            let guarded = block.stmts.iter().position(|statement| matches!(statement,
                Statement::Eval(Rvalue::Call {callee: Callee::Runtime(RuntimeFn::InstanceClassCellGuard), args})
                if args == &vec![Operand::Local(*dest)])).unwrap();
            let published = block
                .stmts
                .iter()
                .position(|statement| {
                    matches!(statement,
                Statement::SetGlobal {value: Operand::Local(local), ..} if local == dest)
                })
                .unwrap();
            assert!(index < finalized && finalized < guarded && guarded < published);
        }
    }
    assert_eq!(prepared, 1);
    assert!(!format!("{program:?}").contains("ValidateOrdinaryBase"));
    passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
    validate::validate(&program).unwrap();
}
