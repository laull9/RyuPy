//! 删除的typed绑定位、动态哨兵与真实实例state的MIR结构回归。
use crate::*;

pub(super) fn compile(source: &str, instance_globals: bool) -> Program {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("delete.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(
        diagnostics.is_empty(),
        "语法检查失败：\n{source}\n{diagnostics:?}"
    );
    let (hir, diagnostics) = ryupy_hir::lower_module(
        &parsed,
        &ryupy_hir::ModuleInfo {
            instance_globals,
            ..Default::default()
        },
        source,
    );
    assert!(
        diagnostics.is_empty(),
        "HIR降级失败：\n{source}\n{diagnostics:?}"
    );
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(
        diagnostics.is_empty(),
        "类型检查失败：\n{source}\n{diagnostics:?}"
    );
    let (program, _, diagnostics) = build_program(&hir, &types);
    assert!(
        diagnostics.is_empty(),
        "MIR构建失败：\n{source}\n{diagnostics:?}"
    );
    assert!(
        validate::validate(&program).is_ok(),
        "MIR校验失败：\n{source}\n{:?}",
        validate::validate(&program)
    );
    program
}

#[test]
fn typed_module_delete_keeps_field_and_checks_before_unbinding() {
    let program = compile("x = 1\ndel x\nx = 2\n", false);
    assert!(
        program
            .globals
            .iter()
            .any(|(_, g)| g.name.ends_with("_x") && g.ty == MirType::I64)
    );
    let dump = pretty::dump(&program);
    assert!(dump.contains("CheckModuleDelete"), "{dump}");
    assert!(!dump.contains("CheckModuleDeleteValue"));
    assert!(!dump.contains("LoadDeletedModuleName"));
    let main = &program.functions[program.entry];
    let writes = main
        .body
        .blocks
        .iter()
        .find_map(|(_, block)| {
            let i = block.stmts.iter().position(|s| {
                matches!(
                    s,
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::CheckModuleDelete),
                        ..
                    })
                )
            })?;
            Some(&block.stmts[i + 1])
        })
        .unwrap();
    assert!(matches!(
        writes,
        Statement::SetGlobal {
            value: Operand::Const(Constant::Bool(false)),
            ..
        }
    ));
}

#[test]
fn dynamic_delete_checks_value_without_builtin_lookup() {
    let program = compile("x = []\ndel x\n", false);
    let dump = pretty::dump(&program);
    assert!(dump.contains("CheckModuleDeleteValue"), "{dump}");
    assert!(dump.contains("MakeUnbound"), "{dump}");
    assert!(!dump.contains("LoadDeletedModuleName"));
}

#[test]
fn only_deleted_builtin_names_use_new_read_helper() {
    let program = compile("len = 1\ndel len\nprint(len([]))\n", false);
    assert!(pretty::dump(&program).contains("LoadDeletedModuleName"));
    let program = compile("x = 1\nprint(x)\n", false);
    assert!(!pretty::dump(&program).contains("ModuleDelete"));
    assert!(!pretty::dump(&program).contains("LoadDeletedModuleName"));
}

#[test]
fn instance_deletion_uses_explicit_owner_and_survives_pipeline() {
    let mut program = compile(
        "x = 1\ndef erase():\n    global x\n    del x\ndef g():\n    global x\n    yield 1\n    del x\n",
        true,
    );
    passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
    assert!(pretty::dump(&program).contains("InstanceDeleteName"));
    assert!(
        program
            .functions
            .iter()
            .all(|(_, f)| f.body.blocks.iter().all(|(_, b)| b
                .stmts
                .iter()
                .all(|s| !matches!(s, Statement::SetGlobal { .. }))))
    );
}

#[test]
fn owner_delete_checks_then_clears_the_same_cell() {
    let program = compile(
        "def outer(x):\n    read = lambda: x\n    del x\n    return read\n",
        false,
    );
    let found = program.functions.iter().any(|(_, f)| {
        f.body.blocks.iter().any(|(_, block)| block.stmts.windows(3).any(|stmts| {
            let [
                Statement::Assign { value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::CellGet), args: checked }, .. },
                Statement::Assign { dest, value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::MakeUnbound), .. } },
                Statement::Eval(Rvalue::Call { callee: Callee::Runtime(RuntimeFn::CellSet), args: written }),
            ] = stmts else { return false };
            matches!((&checked[..], &written[..]),
                ([Operand::Local(a), Operand::Const(Constant::Str(name))], [Operand::Local(b), Operand::Local(value)])
                if name == "x" && a == b && value == dest)
        }))
    });
    assert!(found, "{}", pretty::dump(&program));
}

#[test]
fn suspended_delete_checks_only_the_deletable_slot_after_rebinding() {
    let mut program = compile(
        "def gen(value, keep):\n    yield keep\n    del value\n    value = keep\n    yield value\n",
        false,
    );
    passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
    let mut names = Vec::new();
    for (_, f) in program.functions.iter() {
        for (_, block) in f.body.blocks.iter() {
            for stmt in &block.stmts {
                if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt
                    && let Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::LoadChecked),
                        args,
                    } = value
                    && let Some(Operand::Const(Constant::Str(name))) = args.get(1)
                {
                    names.push(name.as_str());
                }
            }
        }
    }
    assert_eq!(names, ["value", "value"], "{}", pretty::dump(&program));
}

#[test]
fn handler_slot_checks_the_exact_local_before_each_delete_and_read() {
    for (body, deletes, reads) in [
        ("del tb", 1, 0),
        ("tb = None\n        del tb\n        return tb", 1, 1),
        ("tb = None\n        del tb\n        del tb", 2, 0),
        (
            "tb = None\n        del tb\n        tb = te\n        return tb",
            1,
            1,
        ),
    ] {
        let source = format!(
            "def f(action):\n    try: action()\n    except TypeError as te:\n        {body}\n"
        );
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, errors) = ryupy_syntax::parse(db.add("handler.py", source.as_str()), &source);
        assert!(errors.is_empty(), "{errors:?}");
        let info = ryupy_hir::ModuleInfo {
            instance_globals: true,
            instance_capabilities: ryupy_base::InstanceCapabilities {
                ordinary_name_handlers: true,
                relative_from_import: true,
                ..Default::default()
            },
            ..Default::default()
        };
        let (hir, errors) = ryupy_hir::lower_module(&parsed, &info, &source);
        assert!(errors.is_empty(), "{errors:?}");
        let (types, errors) = ryupy_ty::check_module(&hir);
        assert!(errors.is_empty(), "{errors:?}");
        let (program, _, errors) = build_program(&hir, &types);
        assert!(errors.is_empty(), "{errors:?}");
        validate::validate(&program).unwrap();
        let mut checks = 0;
        let mut clears = 0;
        for (_, f) in program.functions.iter() {
            for (_, block) in f.body.blocks.iter() {
                for (i, stmt) in block.stmts.iter().enumerate() {
                    let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::LoadChecked),
                                args,
                            },
                        ..
                    } = stmt
                    else {
                        continue;
                    };
                    let [Operand::Local(slot), Operand::Const(Constant::Str(name))] = &args[..]
                    else {
                        continue;
                    };
                    if name != "tb" {
                        continue;
                    }
                    checks += 1;
                    if matches!(
                        block.stmts.get(i + 1),
                        Some(Statement::Assign {
                            dest,
                            value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::MakeUnbound), .. },
                        }) if slot == dest
                    ) {
                        clears += 1;
                    }
                }
            }
        }
        assert_eq!(
            (checks, clears),
            (deletes + reads, deletes),
            "{}",
            pretty::dump(&program)
        );
    }
}
