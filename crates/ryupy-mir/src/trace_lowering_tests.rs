//! 审计旁证保持真实 IR，不改变 Legacy 编译或伪造最终资格。
use crate::*;

#[test]
fn audit_build_and_link_preserve_real_generator_and_parameter_origins() {
    let source = include_str!("../../../tests/cases/generator_dynamic/frames/entry.py");
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("other_source.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty());
    let (hir, diagnostics) = ryupy_hir::lower_module(&parsed, &Default::default(), source);
    assert!(diagnostics.is_empty());
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty());
    let (ordinary, _, diagnostics) = build_program(&hir, &types);
    assert!(diagnostics.is_empty());
    let (program, exports, diagnostics, origins) = trace_lowering::build_for_audit(&hir, &types);
    assert!(diagnostics.is_empty());
    assert_eq!(format!("{ordinary:?}"), format!("{program:?}"));
    assert_eq!(origins.generators.len(), 1);
    let generator = &origins.generators[0];
    assert_ne!(generator.factory, generator.resume);
    assert_eq!(
        program.functions[generator.resume].params,
        vec![generator.frame_parameter]
    );
    for parameter in &program.functions[generator.factory].params {
        let slot = parameter.into_raw().into_u32() as usize + 4;
        assert!(
            matches!(generator.initial_slots[slot], Operand::Local(local) if local == *parameter)
        );
    }
    let meta = UnitMeta {
        instance_capabilities: Default::default(),
        execution: ModuleExecutionKind::LegacySingleton,
        environment_reason: "trace-audit-only".into(),
        location: Default::default(),
        file_backed_by_global: false,
        is_package: false,
        protected_exports: Vec::new(),
        name: "__main__".into(),
        package: String::new(),
        file: "other_source.py".into(),
        exports,
    };
    let (linked, maps) = trace_lowering::link_for_audit(vec![(program, meta)], 0);
    let audit = trace_final_audit::inspect(&linked, &origins, &maps);
    assert!(
        audit.mapping_errors.is_empty(),
        "{:?}",
        audit.mapping_errors
    );
    assert!(!audit.operations.is_empty());
    assert!(
        audit
            .operations
            .iter()
            .any(|site| matches!(site.operation, Rvalue::MakeGenerator { .. }))
    );
    // 缺失link来源必须拒绝审计，而不能借单模块下标碰巧相等放行。
    assert!(
        !trace_final_audit::inspect(&linked, &origins, &[])
            .mapping_errors
            .is_empty()
    );
}

#[test]
fn explicit_raise_orders_binding_before_preparation_without_trace_admission() {
    let source = "# 保留源码行\nraise ValueError(\"x\") from None\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("ordered.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty());
    let (hir, diagnostics) = ryupy_hir::lower_module(&parsed, &Default::default(), source);
    assert!(diagnostics.is_empty());
    let facts = trace_domain::analyze(&hir);
    assert!(facts.converged && !facts.refusals.is_empty());
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty());
    let (program, _, diagnostics) = build_program(&hir, &types);
    #[cfg(feature = "trace-adapter-test")]
    {
        drop(program);
        let [error] = diagnostics.as_slice() else {
            panic!("S2a 必须拒绝显式原因");
        };
        assert_eq!(error.code, Some("E0305"));
        let (_, module) = hir.functions.iter().next().unwrap();
        assert_eq!(
            error.primary.span,
            ryupy_base::Span::new(file, module.range)
        );
    }
    #[cfg(not(feature = "trace-adapter-test"))]
    {
        assert!(diagnostics.is_empty());
        validate::validate(&program).unwrap();
        let body = &program.functions[program.entry].body;
        let block = &body.blocks[body.entry];
        let mut calls = Vec::new();
        let mut line = 0;
        for stmt in &block.stmts {
            if let Statement::Line(n) = stmt {
                line = *n;
            }
            if let Statement::Assign {
                dest,
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(kind),
                        args,
                    },
            } = stmt
                && matches!(kind, RuntimeFn::WithCause | RuntimeFn::RaisePrepareExplicit)
            {
                assert_eq!(line, 2);
                calls.push((*kind, *dest, args.as_slice()));
            }
        }
        let [(bind, bound, args), (prepare, ready, input)] = calls.as_slice() else {
            panic!("显式原因必须仅绑定和准备一次");
        };
        assert_eq!(*bind, RuntimeFn::WithCause);
        assert_eq!(*prepare, RuntimeFn::RaisePrepareExplicit);
        assert!(matches!(args, [Operand::Local(a), Operand::Local(b)] if a != b));
        assert!(matches!(input, [Operand::Local(id)] if id == bound));
        assert!(matches!(
            &block.terminator,
            Terminator::Raise { value: Some(Operand::Local(id)), cause: None } if id == ready
        ));
    }
}

#[test]
fn condition_lines_follow_executed_operands_and_restore_before_truth() {
    let source = concat!(
        "def choose(enabled, data, predicate):\n",
        "    if enabled and not (\n",
        "        data is None and predicate(data)\n",
        "    ):\n",
        "        return 1\n",
        "    elif (\n",
        "        predicate(enabled)\n",
        "    ):\n",
        "        return 2\n",
        "    return 3\n",
    );
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("condition.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty());
    let (hir, diagnostics) = ryupy_hir::lower_module(&parsed, &Default::default(), source);
    assert!(diagnostics.is_empty());
    let function = &hir.functions[hir.top_functions[0]];
    let mut facts: Vec<_> = function.body.condition_lines.values().copied().collect();
    facts.sort_unstable();
    assert_eq!(facts, [(3, 2), (3, 2), (7, 6)]);
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty());
    let (program, _, diagnostics) = build_program(&hir, &types);
    assert!(diagnostics.is_empty());
    validate::validate(&program).unwrap();
    let mut events = Vec::new();
    for (_, function) in program.functions.iter() {
        for (id, block) in function.body.blocks.iter() {
            for (i, stmt) in block.stmts.iter().enumerate() {
                let Statement::Line(line @ (3 | 7)) = stmt else {
                    continue;
                };
                assert_ne!(id, function.body.entry);
                let after = &block.stmts[i + 1..];
                let end = after
                    .iter()
                    .position(|s| matches!(s, Statement::Line(_)))
                    .expect("条件叶完成后必须恢复语句行");
                assert_ne!(end, 0);
                for step in &after[..end] {
                    if let Statement::Assign { value, .. } = step {
                        assert!(!matches!(value, Rvalue::DynTruthy { .. }));
                        assert!(!matches!(
                            value,
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::DynTruthy),
                                ..
                            }
                        ));
                    }
                }
                let Statement::Line(header) = after[end] else {
                    unreachable!()
                };
                events.push((*line, header));
            }
        }
    }
    events.sort_unstable();
    assert_eq!(events, facts);
}
