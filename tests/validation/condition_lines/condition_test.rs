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
