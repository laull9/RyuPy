//! 子类回调只接受可验证的实例单基 cell，不能借替换 ABI 或调换时序取得能力。
use super::*;
use ryupy_base::InstanceCapabilities;

fn ordinary() -> InstanceCapabilities {
    InstanceCapabilities {
        ordinary_name_handlers: true,
        relative_from_import: true,
        ..Default::default()
    }
}

#[test]
fn subclass_cell_requires_unique_matching_finish_after_finalize() {
    let source = "class C(Base):\n    def read(self):\n        return __class__\n";
    for mutation in 0..5 {
        let mut program = compile_with(source, ordinary());
        passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
        validate::validate(&program).unwrap();
        let (_, cell) = plan(&program);
        let body = &mut program.functions[cell.owner].body.blocks[cell.completion].stmts;
        let at = body
            .iter()
            .position(|stmt| is_call(stmt, RuntimeFn::InstanceFinishSubclassCell))
            .unwrap();
        assert!(is_call(&body[at - 1], RuntimeFn::FinalizeOrdinaryClass));
        match mutation {
            0 => body.swap(at - 1, at),
            1 => body.push(body[at].clone()),
            2 => {
                body.remove(at);
            }
            3 => {
                for (_, f) in program.functions.iter_mut() {
                    f.instance_capabilities.aot_class_guards = true;
                }
            }
            _ => {
                body[at] = Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::CellSet),
                    args: vec![
                        Operand::Local(cell.cell),
                        Operand::Local(cell.original_class),
                    ],
                });
            }
        }
        assert!(
            errors(&program)
                .iter()
                .any(|error| error.contains("唯一 CellNew"))
        );
    }
}

#[test]
fn subclass_cell_excludes_other_domains_and_no_cell() {
    let source = "class C(Base):\n    def read(self): return __class__\n";
    for caps in [
        InstanceCapabilities::default(),
        InstanceCapabilities {
            aot_class_guards: true,
            ..ordinary()
        },
        InstanceCapabilities {
            package_globals: true,
            direct_globals: true,
            ..ordinary()
        },
        InstanceCapabilities {
            provider_namespace: true,
            ..ordinary()
        },
        InstanceCapabilities {
            entry_namespace: true,
            ..ordinary()
        },
    ] {
        let program = compile_with(source, caps);
        let dump = pretty::dump(&program);
        assert!(!dump.contains("InstanceFinishSubclassCell"), "{dump}");
        assert!(dump.contains("InstanceClassCellGuard"), "{dump}");
    }
    let plain = "class C(Base):\n    def read(self): return 1\n";
    let dump = pretty::dump(&compile_with(plain, ordinary()));
    assert!(!dump.contains("InstanceFinishSubclassCell"), "{dump}");
    assert!(!dump.contains("CellNew"), "{dump}");
}
