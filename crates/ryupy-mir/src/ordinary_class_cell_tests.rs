//! 真实普通模块 class cell 及独立链接身份；每个变异都从有效前端生成的实际MIR开始。
use crate::*;

const ROOT: &str = "class C:\n    def defining(self): return __class__\n";
const DECORATED: &str = "class Replacement: pass\ndef decorate(c): return Replacement\n@decorate\nclass C:\n    def defining(self):\n        def inner(): return __class__\n        return inner\n";

fn unit(name: &str, source: &str) -> (Program, UnitMeta) {
    let mut sources = ryupy_base::SourceDb::default();
    let file = sources.add("same.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    let (hir, errors) = ryupy_hir::lower_module(
        &parsed,
        &ryupy_hir::ModuleInfo {
            name: name.into(),
            file: "same.py".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        },
        source,
    );
    assert!(errors.is_empty(), "{errors:?}");
    let (types, errors) = ryupy_ty::check_module(&hir);
    assert!(errors.is_empty(), "{errors:?}");
    let (program, exports, errors) = build_program(&hir, &types);
    assert!(errors.is_empty(), "{errors:?}");
    source_provenance::require_program(&program).unwrap();
    (
        program,
        UnitMeta {
            instance_capabilities: Default::default(),
            execution: ModuleExecutionKind::LegacySingleton,
            environment_reason: "source-test".into(),
            location: Default::default(),
            file_backed_by_global: true,
            is_package: false,
            protected_exports: vec![],
            name: name.into(),
            package: "".into(),
            file: "same.py".into(),
            exports,
        },
    )
}

fn plan(program: &Program) -> (ClassDefId, ClassCellDefinition) {
    program
        .classes
        .iter()
        .find_map(|(id, c)| {
            c.class_cell
                .as_ref()
                .filter(|cell| cell.ordinary.is_some())
                .map(|cell| (id, cell.clone()))
        })
        .unwrap()
}

#[test]
fn ordinary_module_cell_pipeline_keeps_original_and_public_binding() {
    for source in [
        ROOT,
        DECORATED,
        "class C:\n    @classmethod\n    def read(cls): return __class__, cls\n",
    ] {
        let (mut program, _) = unit("actual", source);
        let (_, cell) = plan(&program);
        assert_eq!(cell.owner, program.entry);
        assert!(cell.lexical.is_none());
        assert!(
            cell.captures
                .iter()
                .all(|c| c.source == ClassCellEnvSource::Parameter)
        );
        assert_eq!(
            cell.ordinary.unwrap().internal == cell.ordinary.unwrap().public,
            source != DECORATED
        );
        passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
        source_provenance::require_program(&program).unwrap();
    }
}

#[test]
fn ordinary_module_cell_rejects_wrong_slot_owner_constructor_and_env() {
    for mutation in 0..8 {
        let (mut program, _) = unit("actual", DECORATED);
        let (id, cell) = plan(&program);
        let owner = &mut program.functions[cell.owner];
        match mutation {
            0 => {
                program.classes[id]
                    .class_cell
                    .as_mut()
                    .unwrap()
                    .ordinary
                    .as_mut()
                    .unwrap()
                    .internal = cell.ordinary.unwrap().public
            }
            1 => {
                program.classes[id]
                    .class_cell
                    .as_mut()
                    .unwrap()
                    .ordinary
                    .as_mut()
                    .unwrap()
                    .public = cell.ordinary.unwrap().internal
            }
            2 => program.classes[id].class_cell.as_mut().unwrap().owner = cell.captures[0].function,
            3 => {
                for (_, block) in owner.body.blocks.iter_mut() {
                    for statement in &mut block.stmts {
                        if let Statement::Assign {
                            dest,
                            value:
                                Rvalue::Call {
                                    callee: Callee::Runtime(RuntimeFn::MakeClass),
                                    args,
                                },
                        } = statement
                            && *dest == cell.original_class
                        {
                            args[2] = Operand::Const(Constant::None);
                        }
                    }
                }
            }
            4 => {
                for (_, block) in owner.body.blocks.iter_mut() {
                    for statement in &mut block.stmts {
                        if let Statement::Assign {
                            value: Rvalue::MakeFunction { func, env, .. },
                            ..
                        } = statement
                            && let Some(capture) =
                                cell.captures.iter().find(|c| c.function == *func)
                        {
                            env[capture.index] = Operand::Local(cell.original_class);
                        }
                    }
                }
            }
            6 => {
                let block = &mut owner.body.blocks[cell.completion];
                let before = block
                    .stmts
                    .iter()
                    .position(|stmt| {
                        matches!(stmt, Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::CellSet), args
                        }) if matches!(args.first(), Some(Operand::Local(raw)) if *raw == cell.cell))
                    })
                    .unwrap();
                block.stmts.insert(
                    before,
                    Statement::SetGlobal {
                        dest: cell.ordinary.unwrap().public,
                        value: Operand::Local(cell.original_class),
                    },
                );
            }
            7 => {
                let f = &mut program.functions[cell.captures[0].function];
                f.body.blocks[f.body.entry]
                    .stmts
                    .push(Statement::SetGlobal {
                        dest: cell.ordinary.unwrap().internal,
                        value: Operand::Const(Constant::Null),
                    });
            }
            _ => {
                let block = &mut owner.body.blocks[cell.completion];
                let index = block
                    .stmts
                    .iter()
                    .position(|stmt| crate::ordinary_class_cells::is_internal_store(stmt, &cell))
                    .unwrap();
                let store = block.stmts.remove(index);
                let before = block
                    .stmts
                    .iter()
                    .position(|stmt| {
                        matches!(stmt, Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::CellSet), args
                }) if matches!(args.first(), Some(Operand::Local(raw)) if *raw == cell.cell))
                    })
                    .unwrap();
                block.stmts.insert(before, store);
            }
        }
        let errors = validate::validate(&program).expect_err("真实来源损坏必须拒绝");
        if mutation == 6 {
            assert!(
                errors
                    .iter()
                    .any(|error| error.contains("填充前不得写真实公开绑定"))
            );
        }
        if mutation == 7 {
            assert!(
                errors
                    .iter()
                    .any(|error| error.contains("定义 cell/原类/实例入口来源非法"))
            );
        }
    }
}

#[test]
fn ordinary_module_cell_link_relocates_two_homonymous_real_sources() {
    let first = unit("first", ROOT);
    let second = unit("second", DECORATED);
    let first_globals = first.0.globals.len();
    let second_global = plan(&second.0).1.ordinary.unwrap().internal;
    let mut linked = link(vec![first, second], 0);
    validate::validate_linked_exports(&linked).unwrap();
    let plans: Vec<_> = linked
        .classes
        .iter()
        .filter_map(|(id, c)| {
            c.class_cell
                .as_ref()
                .filter(|cell| cell.ordinary.is_some())
                .map(|cell| (id, cell.clone()))
        })
        .collect();
    assert_eq!(plans.len(), 2);
    assert_eq!(
        plans[1].1.ordinary.unwrap().internal.into_raw().into_u32() as usize,
        first_globals + second_global.into_raw().into_u32() as usize
    );
    linked.classes[plans[1].0]
        .class_cell
        .as_mut()
        .unwrap()
        .ordinary
        .as_mut()
        .unwrap()
        .public = plans[0].1.ordinary.unwrap().public;
    assert!(validate::validate_linked_exports(&linked).is_err());
}

#[test]
fn ordinary_module_cell_retains_existing_unknown_layout_and_generator_boundaries() {
    for source in [
        "class C(object):\n    def read(self): return __class__\n",
        "class C:\n    def gen(self): yield __class__\n",
        "class C:\n    def read(self): return __class__\n    def dictionary(self): return self.__dict__\n",
        "class C:\n    def local(self, __class__): return __class__\n",
    ] {
        let (program, _) = unit("boundary", source);
        assert!(program.classes.iter().all(|(_, c)| {
            c.class_cell
                .as_ref()
                .is_none_or(|cell| cell.ordinary.is_none())
        }));
    }
}
