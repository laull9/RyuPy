//! Genuine HIR → MIR → linker fixtures. Confirm that the provenance verifier, not
//! an unrelated register/type mismatch, independently detects invalid control flow.
use super::{source_unit, *};

const SOURCE: &str = "class M(type):\n    def __call__(cls):\n        return type.__call__(cls)\nclass N(type):\n    pass\nclass X(metaclass=M):\n    __slots__=()\n";

fn fixture() -> LinkedProgram {
    let linked = link(vec![source_unit("unit", SOURCE)], 0);
    source_provenance::require_linked(&linked).unwrap();
    linked
}

fn find(body: &Body, op: RuntimeFn, name: Option<&str>) -> (BlockId, usize) {
    body.blocks
        .iter()
        .find_map(|(id, b)| {
            b.stmts.iter().position(|s| matches!(s,
            Statement::Assign { value:Rvalue::Call {callee:Callee::Runtime(actual),args}, .. }
            if *actual==op && name.is_none_or(|n|
                matches!(args.first(),Some(Operand::Const(Constant::Str(tag))) if tag == n))
        )).map(|pos|(id,pos))
        })
        .expect("missing genuine declaration or call")
}

fn go(body: &Body, from: BlockId) -> BlockId {
    let Terminator::Goto(next) = body.blocks[from].terminator else {
        panic!("not linear")
    };
    next
}

fn branch(yes: BlockId, no: BlockId) -> Terminator {
    Terminator::Branch {
        cond: Operand::Const(Constant::Bool(true)),
        then_: yes,
        else_: no,
    }
}

fn reject(linked: &LinkedProgram, mutation: usize) {
    let errors = source_provenance::require_linked(linked).unwrap_err();
    assert!(
        errors
            .iter()
            .any(|why| why.contains("元类签发需入口唯一正常路径")),
        "unexpected rejection for mutation {mutation}: {errors:?}"
    );
}

#[test]
fn owned_type_order_is_control_flow_not_arena_order() {
    let mut linked = fixture();
    let entry = linked.modules[linked.entry].init;
    let body = &mut linked.functions[entry].body;
    let (a, _) = find(body, RuntimeFn::PrepareOwnedType, Some("N"));
    let (b, _) = find(body, RuntimeFn::PrepareOwnedType, Some("X"));
    assert_ne!(a, b);
    assert_ne!(a, body.entry);
    assert_ne!(b, body.entry);
    assert!(body.regions.iter().all(|r| r.try_len == 1
        && ![r.try_start, r.handler].contains(&a)
        && ![r.try_start, r.handler].contains(&b)));
    // Swap two unprotected continuations and preserve every edge. The old flattened
    // order would now see X before N. Region membership and true execution do not change.
    let tmp = body.blocks[a].clone();
    body.blocks[a] = body.blocks[b].clone();
    body.blocks[b] = tmp;
    for (_, block) in body.blocks.iter_mut() {
        if let Terminator::Goto(to) = &mut block.terminator {
            if *to == a {
                *to = b;
            } else if *to == b {
                *to = a;
            }
        }
    }
    assert_eq!(find(body, RuntimeFn::PrepareOwnedType, Some("N")).0, b);
    assert_eq!(find(body, RuntimeFn::PrepareOwnedType, Some("X")).0, a);
    source_provenance::require_linked(&linked).unwrap();
}

#[test]
fn owned_type_control_flow_mutants_fail_closed() {
    for mutation in 0..10 {
        let mut linked = fixture();
        let entry = linked.modules[linked.entry].init;
        let body = &mut linked.functions[entry].body;
        let (head, index) = find(body, RuntimeFn::PrepareOwnedType, Some("M"));
        let protected = go(body, head);
        let publish = go(body, protected);
        let (last, _) = find(body, RuntimeFn::PrepareOwnedType, Some("X"));
        let tail = go(body, go(body, last));
        let handler = body
            .regions
            .iter()
            .find(|r| r.try_start == protected)
            .unwrap()
            .handler;
        // finish_function always shares a TracePopTo + Return epilogue.
        let epilogue = go(body, tail);
        assert!(matches!(
            body.blocks[epilogue].terminator,
            Terminator::Return(_)
        ));
        let done = Terminator::Goto(epilogue);
        match mutation {
            0 => {
                // Split predecessor: both branches reach body but it is no longer a unique Goto.
                let bypass = body.blocks.alloc(BasicBlock {
                    stmts: vec![],
                    terminator: Terminator::Goto(protected),
                });
                body.blocks[head].terminator = branch(protected, bypass);
            }
            1 => {
                // Return from a reachable branch before Finish.
                body.blocks[head].terminator = branch(epilogue, protected);
            }
            2 => {
                // Bypass first SetGlobal without removing its original statement.
                assert!(matches!(
                    body.blocks[publish].stmts.first(),
                    Some(Statement::SetGlobal { .. })
                ));
                let rest = body.blocks[publish].stmts.split_off(1);
                let term = body.blocks[publish].terminator.clone();
                let join = body.blocks.alloc(BasicBlock {
                    stmts: rest,
                    terminator: term,
                });
                body.blocks[publish].terminator = Terminator::Goto(join);
                body.blocks[protected].terminator = branch(publish, join);
            }
            3 => body.blocks[handler].terminator = Terminator::Goto(publish),
            4 => {
                // "raise original from None" is not a transparent rethrow.
                let Terminator::Raise { cause, .. } = &mut body.blocks[handler].terminator else {
                    panic!()
                };
                *cause = Some(Operand::Const(Constant::None));
            }
            5 => body.blocks[tail].terminator = Terminator::Goto(head),
            6 => {
                let replay = body.blocks[head].stmts[index].clone();
                body.blocks.alloc(BasicBlock {
                    stmts: vec![replay],
                    terminator: done,
                });
            }
            7 => {
                // Even an unreachable extra predecessor must be rejected.
                body.blocks.alloc(BasicBlock {
                    stmts: vec![],
                    terminator: Terminator::Goto(publish),
                });
            }
            8 => {
                // A new tail catch edge into an otherwise unprotected prefix block.
                let suffix = body.blocks.alloc(BasicBlock {
                    stmts: vec![],
                    terminator: done,
                });
                body.blocks[tail].terminator = Terminator::Goto(suffix);
                body.regions.push(Region {
                    kind: RegionKind::CatchAll,
                    source_handler_chain: None,
                    try_start: suffix,
                    try_len: 1,
                    handler: publish,
                    exc_local: None,
                });
            }
            9 => {
                // An outer handler catches the cleanup rethrow and resumes success.
                let landing = body.blocks.alloc(BasicBlock {
                    stmts: vec![],
                    terminator: done,
                });
                body.regions.push(Region {
                    kind: RegionKind::CatchAll,
                    source_handler_chain: None,
                    try_start: handler,
                    try_len: 1,
                    handler: landing,
                    exc_local: None,
                });
            }
            _ => unreachable!(),
        }
        reject(&linked, mutation);
    }
}

#[test]
fn owned_type_capture_needs_reachable_site_and_real_dominating_type() {
    for mutation in 0..4 {
        let mut linked = fixture();
        let method = linked
            .functions
            .iter()
            .find_map(|(id, f)| {
                f.body
                    .blocks
                    .iter()
                    .any(|(_, b)| {
                        b.stmts.iter().any(|s| {
                            matches!(
                                s,
                                Statement::Assign {
                                    value: Rvalue::Call {
                                        callee: Callee::Runtime(RuntimeFn::CaptureOwnedTypeCall),
                                        ..
                                    },
                                    ..
                                }
                            )
                        })
                    })
                    .then_some(id)
            })
            .unwrap();
        let body = &mut linked.functions[method].body;
        let (first, index) = find(body, RuntimeFn::CaptureOwnedTypeCall, None);
        let end = body.blocks[first].terminator.clone();
        let capture = body.blocks[first].stmts[index].clone();
        match mutation {
            0 => {
                body.blocks.alloc(BasicBlock {
                    stmts: vec![capture],
                    terminator: end,
                });
            }
            1 => {
                // Move the only signed capture into an unreachable block, keeping total count.
                let rest = body.blocks[first].stmts.split_off(index - 1);
                body.blocks.alloc(BasicBlock {
                    stmts: rest,
                    terminator: end,
                });
            }
            2 => {
                // One predecessor reaches capture without evaluating TypeObject.
                let rest = body.blocks[first].stmts.split_off(index);
                let root = body.blocks[first].stmts.pop().unwrap();
                let join = body.blocks.alloc(BasicBlock {
                    stmts: rest,
                    terminator: end,
                });
                let via = body.blocks.alloc(BasicBlock {
                    stmts: vec![root],
                    terminator: Terminator::Goto(join),
                });
                body.blocks[first].terminator = branch(via, join);
            }
            3 => {
                let Statement::Assign {
                    value: Rvalue::Call { args, .. },
                    ..
                } = &mut body.blocks[first].stmts[index]
                else {
                    panic!()
                };
                args[1] = Operand::Const(Constant::I64(i64::MAX));
            }
            _ => unreachable!(),
        }
        reject(&linked, mutation);
    }
}

#[test]
fn owned_type_real_sources_preserve_proof_through_default_pipeline() {
    for source in [
        include_str!("../../../tests/aot/owned_type/factory_entry.py"),
        include_str!("../../../tests/aot/owned_type/factory_cell.py"),
        include_str!("../../../tests/aot/owned_type/factory_controls.py"),
        include_str!("../../../tests/aot/owned_type/factory_inherit.py"),
        include_str!("../../../tests/aot/owned_type/factory_local.py"),
    ] {
        let (mut program, meta) = source_unit("__main__", source);
        // No vacuous run where the HIR chose the old factory.
        let key = source_provenance::for_function(&program.globals, program.entry).unwrap();
        let GlobalStorage::CodeSource {
            legacy_entry: Some(proof),
            ..
        } = &program.globals[key].storage
        else {
            panic!("missing source");
        };
        assert!(proof.owned_sites.len() >= 2);
        source_provenance::require_program(&program).unwrap();
        crate::passes::run_pipeline(&mut program, &crate::passes::default_pipeline()).unwrap();
        source_provenance::require_program(&program).unwrap();
        let linked = link(vec![(program, meta)], 0);
        source_provenance::require_linked(&linked).unwrap();
    }
}

#[test]
fn owned_type_cell_captures_actual_source_and_refuses_retargeting() {
    const INPUT: &str = include_str!("../../../tests/aot/owned_type/factory_cell.py");
    let (program, meta) = source_unit("unit", INPUT);
    crate::validate::validate(&program).unwrap();
    let cells = program
        .classes
        .iter()
        .filter_map(|(_, c)| c.class_cell.as_ref())
        .collect::<Vec<_>>();
    assert_eq!(cells.len(), 2);
    assert_eq!((cells[0].captures.len(), cells[1].captures.len()), (3, 3));
    let old = cells[0].cell;
    let original = cells[0].original_class;
    let second = cells[1].cell;
    assert_ne!(old, second);
    assert_ne!(cells[1].original_class, cells[1].published_class);
    let mut linked = link(vec![(program, meta)], 0);
    source_provenance::require_linked(&linked).unwrap();
    let id = linked.modules[linked.entry].init;
    let (head, index) = find(
        &linked.functions[id].body,
        RuntimeFn::PrepareOwnedType,
        Some("Product"),
    );
    let guarded = go(&linked.functions[id].body, head);
    let baseline = linked.functions[id].body.blocks[head].stmts.clone();
    let protected = linked.functions[id].body.blocks[guarded].stmts.clone();
    // 把准备移到入口首项：缺前驱分配，必须正常返回拒绝而非越界崩溃。
    let entry = linked.functions[id].body.entry;
    let first = linked.functions[id].body.blocks[entry].stmts.clone();
    for mutation in 0..14 {
        let body = &mut linked.functions[id].body;
        body.blocks[entry].stmts = first.clone();
        body.blocks[head].stmts = baseline.clone();
        body.blocks[guarded].stmts = protected.clone();
        if mutation == 0 {
            let Statement::Assign {
                value: Rvalue::Call { args, .. },
                ..
            } = &mut body.blocks[head].stmts[index]
            else {
                panic!()
            };
            let Operand::Array(a) = &mut args[2] else {
                panic!()
            };
            *a.last_mut().unwrap() = Operand::Local(old);
        } else if mutation == 6 {
            let prepare = body.blocks[head].stmts.remove(index);
            body.blocks[entry].stmts.insert(0, prepare);
        } else if mutation == 7 {
            let Statement::Assign {
                value: Rvalue::Use(Operand::Global(slot)),
                ..
            } = &baseline[index - 2]
            else {
                panic!()
            };
            body.blocks[head].stmts.insert(
                index - 2,
                Statement::SetGlobal {
                    dest: *slot,
                    value: Operand::Local(original),
                },
            );
        } else if mutation == 8 {
            let other = baseline
                .iter()
                .find_map(|s| match s {
                    Statement::Assign {
                        value: Rvalue::Use(Operand::Global(x)),
                        ..
                    } => Some(*x),
                    _ => None,
                })
                .unwrap();
            let Statement::Assign {
                value: Rvalue::Use(Operand::Global(slot)),
                ..
            } = &mut body.blocks[head].stmts[index - 2]
            else {
                panic!()
            };
            assert_ne!(*slot, other);
            *slot = other;
        } else {
            let stmts = &mut body.blocks[guarded].stmts;
            let n = stmts.len();
            match mutation {
                1 => {
                    stmts.swap(n - 3, n - 2);
                }
                2 => {
                    stmts.remove(n - 4);
                }
                3 => {
                    stmts.insert(n - 3, stmts[n - 3].clone());
                }
                4 => {
                    let Statement::Eval(Rvalue::Call { args, .. }) = &mut stmts[n - 3] else {
                        panic!()
                    };
                    args[1] = Operand::Local(original);
                }
                5 => {
                    let env = stmts
                        .iter_mut()
                        .find_map(|stmt| match stmt {
                            Statement::Assign {
                                value: Rvalue::MakeFunction { env, .. },
                                ..
                            } => Some(env),
                            _ => None,
                        })
                        .unwrap();
                    env[0] = Operand::Local(old);
                }
                9 => {
                    let Statement::SetGlobal { value, .. } = &mut stmts[n - 1] else {
                        panic!()
                    };
                    *value = Operand::Local(original);
                }
                10 | 11 | 13 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut stmts[n - 2]
                    else {
                        panic!()
                    };
                    if mutation == 10 {
                        args[0] = Operand::Local(original);
                    } else if mutation == 13 {
                        // 另一处已冻结的合法临时值也不是本声明的装饰器。
                        let wrong = baseline[..index - 2]
                            .iter()
                            .find_map(|s| match s {
                                Statement::Assign {
                                    dest,
                                    value: Rvalue::Use(Operand::Global(_)),
                                } => Some(*dest),
                                _ => None,
                            })
                            .unwrap();
                        assert_ne!(args[0], Operand::Local(wrong));
                        args[0] = Operand::Local(wrong);
                    } else {
                        args[1] = Operand::Array(vec![Operand::Local(original)]);
                    }
                }
                12 => {
                    let Statement::SetGlobal { value, .. } = &mut stmts[n - 1] else {
                        panic!()
                    };
                    let Statement::Assign { dest, .. } = &protected[n - 5] else {
                        panic!()
                    };
                    *value = Operand::Local(*dest);
                }
                _ => unreachable!(),
            }
        }
        assert!(
            source_provenance::require_linked(&linked).is_err(),
            "accepted mutation {mutation}"
        );
    }
}
