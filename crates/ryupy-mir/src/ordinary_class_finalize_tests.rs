//! 普通类终结是effectful void调用；错误ABI形态必须在生成CIL前拒绝。
use crate::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};

fn sample(assign: bool, array: bool, args: Vec<Operand>) -> crate::Program {
    let mut p = crate::module_capture_tests::program(Statement::Line(1));
    let f = &mut p.functions[p.entry];
    let dest = f.body.locals.iter().next().unwrap().0;
    let value = if array {
        Rvalue::CallWithArgs {
            callee: RuntimeFn::FinalizeOrdinaryClass,
            prefix: args,
            args: vec![],
        }
    } else {
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),
            args,
        }
    };
    f.body.blocks[f.body.entry].stmts = vec![if assign {
        Statement::Assign { dest, value }
    } else {
        Statement::Eval(value)
    }];
    p
}
#[test]
fn finalize_ordinary_class_accepts_only_one_dynamic_argument_void_eval() {
    let args = vec![Operand::Const(Constant::Null)];
    assert!(crate::validate::validate(&sample(false, false, args.clone())).is_ok());
    for assign in [false, true] {
        assert!(crate::validate::validate(&sample(assign, true, args.clone())).is_err());
    }
    assert!(crate::validate::validate(&sample(true, false, args.clone())).is_err());
    for args in [
        vec![],
        vec![Operand::Const(Constant::I64(1))],
        vec![args[0].clone(), args[0].clone()],
    ] {
        assert!(crate::validate::validate(&sample(false, false, args)).is_err());
    }
}
#[test]
fn finalize_ordinary_class_is_preserved_by_dead_value_elimination() {
    use crate::passes::MirPass;
    let mut p = sample(false, false, vec![Operand::Const(Constant::Null)]);
    let f = &mut p.functions[p.entry];
    crate::passes::dead_values::DeadValues.run(f);
    assert!(matches!(
        f.body.blocks[f.body.entry].stmts.as_slice(),
        [Statement::Eval(Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),
            ..
        })]
    ));
    assert_eq!(f.body.locals.len(), 1);
    assert_eq!(f.ret, MirType::Unit);
}

#[cfg(feature = "native-ordinary-set-name")]
#[test]
fn named_root_finalizes_real_local_before_public_class_and_module_storage() {
    let source = "class Literal:\n    field=9\nclass Descriptor:\n    def __set_name__(self, owner, name):\n        pass\nclass Owner:\n    field=Descriptor()\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("named_root.py", source);
    let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (hir, diagnostics) = ryupy_hir::lower_module(&parsed, &Default::default(), source);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let owner = hir
        .classes
        .iter()
        .find(|(_, c)| c.name.as_str() == "Owner")
        .unwrap()
        .1;
    let literal = hir
        .classes
        .iter()
        .find(|(_, c)| c.name.as_str() == "Literal")
        .unwrap()
        .1;
    assert!(owner.ordinary_set_name_root && owner.decorated_binding.is_some());
    assert!(!literal.ordinary_set_name_root && literal.decorated_binding.is_none());
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    let (mut program, _, diagnostics) = crate::build_program(&hir, &types);
    assert!(diagnostics.is_empty(), "{diagnostics:?}");
    crate::validate::validate(&program).unwrap();
    for round in 0..2 {
        let mut calls = 0;
        for (_, block) in program.functions[program.entry].body.blocks.iter() {
            for (index, statement) in block.stmts.iter().enumerate() {
                let Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::FinalizeOrdinarySetNameRoot),
                    args,
                }) = statement
                else {
                    continue;
                };
                let [Operand::Local(owner)] = args.as_slice() else {
                    panic!("named root not local")
                };
                calls += 1;
                let stores: Vec<_> = block
                    .stmts
                    .iter()
                    .enumerate()
                    .filter_map(|(at, stmt)| {
                        let Statement::SetGlobal {
                            dest,
                            value: Operand::Local(value),
                        } = stmt
                        else {
                            return None;
                        };
                        (value == owner).then_some((at, &program.globals[*dest].name))
                    })
                    .collect();
                assert!(!stores.is_empty() && stores.iter().all(|(at, _)| *at > index));
                assert!(stores.iter().any(|(_, name)| name.contains("_Owner")));
            }
        }
        assert_eq!(calls, 1);
        if round == 0 {
            crate::passes::run_pipeline(&mut program, &crate::passes::default_pipeline()).unwrap();
            crate::validate::validate(&program).unwrap();
        }
    }
}
