//! Actual compiler owner/range/value-flow mutations: not hand-made names-as-identity fixtures.
use ryupy_mir::{Callee, Constant, LinkedProgram, Operand, RuntimeFn, Rvalue, Statement};

fn compile() -> LinkedProgram {
    let temp = crate::test_temp::Root::new("closed-graph");
    std::fs::write(
        temp.join("left.py"),
        "def f(n):\n    return n+1\nprint(f(1))\n",
    )
    .unwrap();
    std::fs::write(temp.join("right.py"), "def f(n):\n    return n+2\n").unwrap();
    std::fs::write(
        temp.join("entry.py"),
        "import left\nimport right\nsink=0\nprint(left.f(2),right.f(3))\n",
    )
    .unwrap();
    let mut sess = crate::Session {
        experimental_closed_native_registration: true,
        ..Default::default()
    };
    let (linked, _, resources) =
        crate::compile_linked_locations(&mut sess, &temp.join("entry.py"), &[], true, None, true)
            .unwrap();
    assert!(resources.is_none());
    let plan = linked.native_modules.closed_registration.as_ref().unwrap();
    assert_eq!(plan.graph().unwrap().len(), 3);
    assert!(plan.validate(&linked).is_ok());
    linked
}
fn reject(program: &LinkedProgram) {
    let plan = program.native_modules.closed_registration.as_ref().unwrap();
    let error = plan
        .validate(program)
        .expect_err("mutated actual compiler graph falsely retained roots");
    assert!(error.contains("静态原生注册根"), "{error}");
}
#[test]
fn closed_graph_rejects_actual_import_owner_swap() {
    let mut p = compile();
    let entry = p.modules[p.entry].init;
    let mut changed = false;
    for (_, b) in p.functions[entry].body.blocks.iter_mut() {
        for stmt in &mut b.stmts {
            if let Statement::Assign {
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::ImportModule),
                        args,
                    },
                ..
            } = stmt
            {
                if args.as_slice() == [Operand::Const(Constant::Str("left".into()))] {
                    args[0] = Operand::Const(Constant::Str("right".into()));
                    changed = true;
                }
            }
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_actual_capture_flag_from_different_owner() {
    let mut p = compile();
    let entry = p.modules[p.entry].init;
    let flags = p.functions[entry]
        .body
        .blocks
        .iter()
        .flat_map(|(_, b)| b.stmts.iter())
        .filter_map(|s| match s {
            Statement::Assign {
                value:
                    Rvalue::DynCallMethod {
                        captured: Some(flag),
                        name,
                        ..
                    },
                ..
            } if name == "f" => Some(flag.clone()),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(flags.len(), 2);
    assert_ne!(flags[0], flags[1]);
    let mut changed = false;
    for (_, b) in p.functions[entry].body.blocks.iter_mut() {
        for stmt in &mut b.stmts {
            if let Statement::Assign {
                value:
                    Rvalue::DynCallMethod {
                        captured: Some(flag),
                        name,
                        ..
                    },
                ..
            } = stmt
            {
                if name == "f" && *flag == flags[0] {
                    *flag = flags[1].clone();
                    changed = true;
                }
            }
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_actual_callable_hidden_origin_replacement() {
    let mut p = compile();
    let (_, left) = p.modules.iter().find(|(_, m)| m.name == "left").unwrap();
    let init = left.init;
    let (target, f) = p
        .functions
        .iter()
        .find(|(_, f)| f.source_file == "left.py" && f.name == "f")
        .unwrap();
    let origin = f.dynamic_origin.as_ref().unwrap().owner;
    let slot = f.params.iter().position(|id| *id == origin).unwrap();
    let mut changed = false;
    for (_, b) in p.functions[init].body.blocks.iter_mut() {
        for stmt in &mut b.stmts {
            if let Statement::Assign {
                value:
                    Rvalue::Call {
                        callee: Callee::Fn(id),
                        args,
                    },
                ..
            } = stmt
            {
                if *id == target {
                    args[slot] = Operand::Const(Constant::Null);
                    changed = true;
                }
            }
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_actual_imported_module_escape() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let entry = m.init;
    let target = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let sink = m.exports.iter().find(|e| e.name == "sink").unwrap().value;
    let mut changed = false;
    for (_, b) in p.functions[entry].body.blocks.iter_mut() {
        if let Some((site, value)) = b.stmts.iter().enumerate().find_map(|(i, s)| match s {
            Statement::SetGlobal { dest, value } if *dest == target => Some((i, value.clone())),
            _ => None,
        }) {
            b.stmts
                .insert(site + 1, Statement::SetGlobal { dest: sink, value });
            changed = true;
            break;
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_missing_function_range() {
    let mut p = compile();
    p.source_fn_ranges[1].start = p.source_fn_ranges[1].end;
    reject(&p);
}
#[test]
fn closed_graph_rejects_unknown_runtime_import_after_owner_proof() {
    let mut p = compile();
    let entry = p.modules[p.entry].init;
    let (_, block) = p.functions[entry].body.blocks.iter_mut().next().unwrap();
    block.stmts.push(Statement::Eval(Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::ImportModule),
        args: vec![Operand::Const(Constant::Str("os".into()))],
    }));
    reject(&p);
}

#[test]
fn closed_graph_rejects_late_null_reset_on_real_import_slot() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let mut changed = false;
    for (_, b) in p.functions[init].body.blocks.iter_mut() {
        if let Some(i) = b.stmts.iter().position(
            |s| matches!(s,Statement::SetGlobal{dest,value:Operand::Local(_)} if *dest==slot),
        ) {
            b.stmts.insert(
                i + 1,
                Statement::SetGlobal {
                    dest: slot,
                    value: Operand::Const(Constant::Null),
                },
            );
            changed = true;
            break;
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_duplicate_initial_reset() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let entry = p.functions[init].body.entry;
    let b = &mut p.functions[init].body.blocks[entry];
    let i=b.stmts.iter().position(|s|matches!(s,Statement::SetGlobal{dest,value:Operand::Const(Constant::Null)} if *dest==slot)).unwrap();
    b.stmts.insert(
        i,
        Statement::SetGlobal {
            dest: slot,
            value: Operand::Const(Constant::Null),
        },
    );
    reject(&p);
}
#[test]
fn closed_graph_rejects_wrong_module_initial_reset() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let (_, other) = p.modules.iter().find(|(_, m)| m.name == "right").unwrap();
    let init = other.init;
    let entry = p.functions[init].body.entry;
    p.functions[init].body.blocks[entry].stmts.insert(
        0,
        Statement::SetGlobal {
            dest: slot,
            value: Operand::Const(Constant::Null),
        },
    );
    reject(&p);
}
#[test]
fn closed_graph_rejects_duplicate_publication() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let mut changed = false;
    for (_, b) in p.functions[init].body.blocks.iter_mut() {
        if let Some((i, stmt)) = b.stmts.iter().enumerate().find(
            |(_, s)| matches!(s,Statement::SetGlobal{dest,value:Operand::Local(_)} if *dest==slot),
        ) {
            let again = stmt.clone();
            b.stmts.insert(i + 1, again);
            changed = true;
            break;
        }
    }
    assert!(changed);
    reject(&p);
}

#[test]
fn closed_graph_rejects_actual_import_self_copy() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let mut changed = false;
    for (_, b) in p.functions[init].body.blocks.iter_mut() {
        for stmt in &mut b.stmts {
            if let Statement::SetGlobal { dest, value } = stmt {
                if *dest == slot && matches!(value, Operand::Local(_)) {
                    *value = Operand::Global(slot);
                    changed = true;
                }
            }
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_actual_function_self_copy() {
    let mut p = compile();
    let (_, m) = p.modules.iter().find(|(_, m)| m.name == "left").unwrap();
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "f").unwrap().value;
    let mut changed = false;
    for (_, b) in p.functions[init].body.blocks.iter_mut() {
        for stmt in &mut b.stmts {
            if let Statement::SetGlobal { dest, value } = stmt {
                if *dest == slot && matches!(value, Operand::Local(_)) {
                    *value = Operand::Global(slot);
                    changed = true;
                }
            }
        }
    }
    assert!(changed);
    reject(&p);
}
#[test]
fn closed_graph_rejects_split_actual_function_publication() {
    let mut p = compile();
    let (_, m) = p.modules.iter().find(|(_, m)| m.name == "left").unwrap();
    let init = m.init;
    let public = m.exports.iter().find(|e| e.name == "f").unwrap().value;
    let (target, f) = p
        .functions
        .iter()
        .find(|(_, f)| f.source_file == "left.py" && f.name == "f")
        .unwrap();
    let private = f.dynamic_origin.as_ref().unwrap().source_global.unwrap();
    assert_ne!(public, private);
    let mut changed = false;
    for (_, b) in p.functions[init].body.blocks.iter_mut() {
        let first=b.stmts.iter().position(|s|matches!(s,Statement::Assign{value:Rvalue::MakeFunction{func,..},..} if *func==target));
        let pubsite = b
            .stmts
            .iter()
            .position(|s| matches!(s,Statement::SetGlobal{dest,..} if *dest==public));
        let privsite = b
            .stmts
            .iter()
            .position(|s| matches!(s,Statement::SetGlobal{dest,..} if *dest==private));
        if let (Some(a), Some(bi), Some(c)) = (first, pubsite, privsite) {
            assert!(a < c && c < bi);
            let duplicate = b.stmts[a].clone();
            b.stmts.insert(bi, duplicate);
            changed = true;
            break;
        }
    }
    assert!(changed);
    reject(&p);
}

#[test]
fn closed_graph_accepts_exact_same_block_fresh_local_copy() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let function = &mut p.functions[init];
    let copy = function.body.locals.alloc(ryupy_mir::LocalDecl {
        ty: ryupy_mir::MirType::Dynamic,
        name: None,
        is_cell: false,
    });
    let mut changed = false;
    for (_, b) in function.body.blocks.iter_mut() {
        if let Some((i, original)) = b.stmts.iter().enumerate().find_map(|(i, s)| match s {
            Statement::SetGlobal {
                dest,
                value: Operand::Local(local),
            } if *dest == slot => Some((i, *local)),
            _ => None,
        }) {
            b.stmts[i] = Statement::SetGlobal {
                dest: slot,
                value: Operand::Local(copy),
            };
            b.stmts.insert(
                i,
                Statement::Assign {
                    dest: copy,
                    value: Rvalue::Use(Operand::Local(original)),
                },
            );
            changed = true;
            break;
        }
    }
    assert!(changed);
    assert!(
        p.native_modules
            .closed_registration
            .as_ref()
            .unwrap()
            .validate(&p)
            .is_ok()
    );
}
#[test]
fn closed_graph_rejects_fresh_local_overwritten_before_publication() {
    let mut p = compile();
    let m = &p.modules[p.entry];
    let init = m.init;
    let slot = m.exports.iter().find(|e| e.name == "left").unwrap().value;
    let function = &mut p.functions[init];
    let mut changed = false;
    for (_, b) in function.body.blocks.iter_mut() {
        if let Some((i, original)) = b.stmts.iter().enumerate().find_map(|(i, s)| match s {
            Statement::SetGlobal {
                dest,
                value: Operand::Local(local),
            } if *dest == slot => Some((i, *local)),
            _ => None,
        }) {
            b.stmts.insert(
                i,
                Statement::Assign {
                    dest: original,
                    value: Rvalue::Use(Operand::Const(Constant::Null)),
                },
            );
            changed = true;
            break;
        }
    }
    assert!(changed);
    reject(&p);
}
