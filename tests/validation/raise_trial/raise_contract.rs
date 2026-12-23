// 仅注入临时工作树的真实 typed MIR 正反例，不读取 dump 文本或伪造 CFG。
use ryupy_mir::*;

#[test]
fn explicit_raise_source_abi_and_span() {
    let source = "# 保留首行，检查真实抛出行\nraise ValueError(\"x\") from None\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("unrelated.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (hir, diagnostics) =
        ryupy_hir::lower_module(&parsed, &ryupy_hir::ModuleInfo::default(), source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let eligibility = trace_domain::analyze(&hir);
    assert!(eligibility.converged);
    assert!(eligibility.refusals.contains("语句具有未认证控制流、注入、导入或副作用"));
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (program, _, diagnostics) = build_program(&hir, &types);
    #[cfg(feature = "trace-adapter-test")]
    {
        drop(program);
        assert_eq!(diagnostics.len(), 1, "{diagnostics:?}");
        let error = &diagnostics[0];
        assert_eq!(error.code, Some("E0305"));
        assert!(error.message.contains("S2a probe"));
        let (_, module) = hir.functions.iter().next().unwrap();
        assert_eq!(error.primary.span, ryupy_base::Span::new(file, module.range));
    }
    #[cfg(not(feature = "trace-adapter-test"))]
    {
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        check_order_and_rejections(program);
    }
}

#[cfg(not(feature = "trace-adapter-test"))]
fn check_order_and_rejections(mut program: Program) {
    validate::validate(&program).unwrap();
    let blocks = &program.functions[program.entry].body.blocks;
    let mut sites = Vec::new();
    for (block_id, block) in blocks.iter() {
        let mut line = 0;
        for (index, stmt) in block.stmts.iter().enumerate() {
            if let Statement::Line(n) = stmt {
                line = *n;
            }
            let Statement::Assign {
                dest,
                value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::WithCause), args },
            } = stmt else {
                continue;
            };
            assert_eq!(line, 2);
            let [Operand::Local(left), Operand::Local(right)] = args.as_slice() else {
                panic!("必须保存两侧操作数");
            };
            assert_ne!(left, right);
            let saved = |id| {
                block.stmts[..index].iter().position(|s| {
                    matches!(s, Statement::Assign { dest, value: Rvalue::Use(_) } if *dest == id)
                }).unwrap()
            };
            assert!(saved(*left) < saved(*right));
            let Statement::Assign {
                dest: prepared,
                value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::RaisePrepareExplicit), args: input },
            } = &block.stmts[index + 1] else {
                panic!("必须在绑定成功后才准备异常");
            };
            assert!(matches!(input.as_slice(), [Operand::Local(id)] if id == dest));
            assert!(matches!(&block.terminator, Terminator::Raise {
                value: Some(Operand::Local(id)), cause: None
            } if id == prepared));
            sites.push((block_id, index));
        }
    }
    assert_eq!(sites.len(), 1);
    let (block, index) = sites[0];
    let entry = program.entry;
    // 单独改变结果槽类型后必须拒绝；恢复后再次通过，避免后续负例因前例残留而拒绝。
    let Statement::Assign { dest, .. } = program.functions[entry].body.blocks[block].stmts[index] else {
        unreachable!()
    };
    program.functions[entry].body.locals[dest].ty = MirType::I64;
    let errors = validate::validate(&program).unwrap_err();
    assert!(errors.iter().any(|e| e.contains("固定运行时 ABI 返回槽非法")));
    program.functions[entry].body.locals[dest].ty = MirType::Dynamic;
    validate::validate(&program).unwrap();
    let replace = |program: &mut Program, bad| {
        let stmt = &mut program.functions[entry].body.blocks[block].stmts[index];
        let Statement::Assign { value, .. } = stmt else { unreachable!() };
        *value = bad;
        assert!(validate::validate(program).is_err());
    };
    let reason = Operand::Const(Constant::Null);
    for args in [vec![reason.clone()], vec![reason.clone(), Operand::Const(Constant::I64(1))]] {
        replace(&mut program, Rvalue::Call { callee: Callee::Runtime(RuntimeFn::WithCause), args });
    }
    replace(&mut program, Rvalue::CallWithArgs {
        callee: RuntimeFn::WithCause,
        prefix: vec![reason.clone(), reason],
        args: vec![],
    });
}
