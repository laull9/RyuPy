//! 普通Legacy公开函数直调：真实公共槽先冻结，私有定义只用来验证快路径。
//! 参数按源序求值且各一次；替代函数仍按原实参运行时绑定，不沿旧定义的签名。
use super::BindPlan;
use crate::build::ty_to_mir;
use crate::expr_builder::ExprBuilder;
use crate::mir::*;
use ryupy_hir::{CallArg, FuncId, FunctionKind};
use ryupy_ty::{FuncMode, Ty};

impl ExprBuilder<'_> {
    pub(super) fn call_public_dynamic(
        &mut self,
        function: FuncId,
        args: &[CallArg],
        plan: &BindPlan,
        result_ty: &Ty,
    ) -> Option<Operand> {
        if !self.public_dynamic_candidate(function, result_ty) {
            return None;
        }
        let public = self.fn_globals[&function];
        let private = self.fn_sources[&function];
        let name = self.hir.functions[function].name.to_string();
        let callable = self.runtime_call(
            RuntimeFn::LoadName,
            vec![Operand::Global(public), Operand::Const(Constant::Str(name))],
            MirType::Dynamic,
        );
        // 私有槽只由真实MakeFunction发布PyFunction；IsSame在这个域等价于引用身份。
        // 在实参之前判定：回调即使重绑/重新执行模块，不能改变本次已冻结的被调对象。
        let guard = self.runtime_call(
            RuntimeFn::IsSame,
            vec![callable.clone(), Operand::Global(private)],
            MirType::Bool,
        );
        let mut values = Vec::with_capacity(args.len());
        for arg in args {
            let expression = arg.expr();
            let value = self.build_expr(expression);
            let value = self.coerce(value, &self.ty_of(expression), &MirType::Dynamic);
            values.push((self.snapshot_argument(value), Ty::Dynamic));
        }

        let fast = self.public_call_block();
        let fallback = self.public_call_block();
        let join = self.public_call_block();
        self.blocks[*self.current_bb].terminator = Terminator::Branch {
            cond: guard,
            then_: fast,
            else_: fallback,
        };
        let result = self.alloc_temp(MirType::Dynamic);
        *self.current_bb = fast;
        // 此臂仍按真实原始签名绑定；默认值在显式实参之后从同一个已冻结对象读取。
        let mut bound = self.bind_static_arguments(function, args, plan, Some(&callable), &values);
        bound.push(callable.clone());
        self.push_stmt(Statement::Assign {
            dest: result,
            value: Rvalue::Call {
                callee: Callee::Fn(self.fn_map[&function]),
                args: bound,
            },
        });
        self.blocks[*self.current_bb].terminator = Terminator::Goto(join);

        *self.current_bb = fallback;
        let call = Self::public_call_fallback(callable, args, &values);
        self.push_stmt(Statement::Assign {
            dest: result,
            value: call,
        });
        self.blocks[*self.current_bb].terminator = Terminator::Goto(join);
        *self.current_bb = join;
        Some(self.coerce(Operand::Local(result), &Ty::Dynamic, &ty_to_mir(result_ty)))
    }

    fn public_dynamic_candidate(&self, function: FuncId, result_ty: &Ty) -> bool {
        let target = &self.hir.functions[function];
        // 只处理实际Legacy普通公开顶层槽。外来薄桥/实例/closure及Static结果本轮不扩大。
        if cfg!(feature = "native-forward")
            || self.hir.info.instance_globals
            || self.hir.info.stock_thin_functions
            || self.hir.info.foreign_class_construction
            || self.hir.info.introspection_profile
            || self.hir.legacy_facade
            || target.kind != FunctionKind::User
            || target.is_generator
            || target.is_coroutine
            || !target.closure.free.is_empty()
            || self.types.mode(function) != FuncMode::Dynamic
            || !matches!(result_ty, Ty::Dynamic | Ty::None)
            || !self.hir.top_functions.contains(&function)
            || !self.fn_globals.contains_key(&function)
            || !self.fn_sources.contains_key(&function)
        {
            return false;
        }
        // 真实ModuleExport先发布模块变量；同名冲突和多次定义不猜哪个槽最终公开。
        !self
            .hir
            .vars
            .iter()
            .any(|(_, item)| item.name == target.name)
            && self
                .hir
                .top_functions
                .iter()
                .filter(|id| self.hir.functions[**id].name == target.name)
                .count()
                == 1
    }

    fn public_call_fallback(
        callable: Operand,
        args: &[CallArg],
        values: &[(Operand, Ty)],
    ) -> Rvalue {
        let mut positional = Vec::with_capacity(args.len());
        let mut names = Vec::new();
        let mut keywords = Vec::new();
        for (arg, (value, _)) in args.iter().zip(values) {
            match arg {
                CallArg::Positional(_) => positional.push(value.clone()),
                CallArg::Keyword(name, _) => {
                    names.push(Operand::Const(Constant::Str(name.to_string())));
                    keywords.push(value.clone());
                }
                _ => unreachable!("有星号参数不会取得静态绑定计划"),
            }
        }
        if names.is_empty() && positional.len() <= 3 {
            return Rvalue::DynCallValue {
                callee: callable,
                args: positional,
            };
        }
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::CallValue),
            args: vec![
                callable,
                Operand::Array(positional),
                Operand::Array(names),
                Operand::Array(keywords),
            ],
        }
    }

    fn public_call_block(&mut self) -> BlockId {
        self.blocks.alloc(BasicBlock {
            stmts: Vec::new(),
            terminator: Terminator::Unreachable,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn compile(source: &str) -> Program {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("public.py", source);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (hir, diagnostics) =
            ryupy_hir::lower_module(&parsed, &ryupy_hir::ModuleInfo::default(), source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (types, diagnostics) = ryupy_ty::check_module(&hir);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (program, _, diagnostics) = crate::build_program(&hir, &types);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        crate::validate::validate(&program).unwrap();
        program
    }

    #[test]
    #[cfg(not(feature = "native-forward"))]
    fn real_public_and_private_are_frozen_before_callback() {
        let program = compile(
            "def target(x):\n    return x\ndef argument():\n    return 5\ndef caller():\n    return target(argument())\ncaller()\n",
        );
        let (target_id, target) = program
            .functions
            .iter()
            .find(|(_, f)| f.name == "target")
            .unwrap();
        let (argument_id, _) = program
            .functions
            .iter()
            .find(|(_, f)| f.name == "argument")
            .unwrap();
        let caller = program
            .functions
            .iter()
            .find(|(_, f)| f.name == "caller")
            .unwrap()
            .1;
        let public = target.function_global.unwrap();
        let private = target.dynamic_origin.unwrap().source_global.unwrap();
        assert_ne!(public, private);
        let mut public_load = None;
        let mut guard = None;
        for (_, block) in caller.body.blocks.iter() {
            for stmt in &block.stmts {
                match stmt {
                    Statement::Assign {
                        dest,
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::LoadName),
                                args,
                            },
                    } if args.first() == Some(&Operand::Global(public)) => {
                        assert!(public_load.replace(*dest).is_none());
                    }
                    Statement::Assign {
                        dest,
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::IsSame),
                                args,
                            },
                    } if args.get(1) == Some(&Operand::Global(private)) => {
                        assert_eq!(args[0], Operand::Local(public_load.unwrap()));
                        assert!(guard.replace(*dest).is_none());
                    }
                    Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Fn(id),
                                ..
                            },
                        ..
                    } if *id == argument_id => assert!(guard.is_some()),
                    _ => {}
                }
            }
        }
        let (fast, slow) = caller
            .body
            .blocks
            .iter()
            .find_map(|(_, block)| match &block.terminator {
                Terminator::Branch {
                    cond: Operand::Local(id),
                    then_,
                    else_,
                } if Some(*id) == guard => Some((*then_, *else_)),
                _ => None,
            })
            .unwrap();
        let fast_args = caller.body.blocks[fast]
            .stmts
            .iter()
            .find_map(|stmt| match stmt {
                Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Fn(id),
                            args,
                        },
                    ..
                } if *id == target_id => Some(args),
                _ => None,
            })
            .unwrap();
        let slow_args = caller.body.blocks[slow]
            .stmts
            .iter()
            .find_map(|stmt| match stmt {
                Statement::Assign {
                    value: Rvalue::DynCallValue { callee, args },
                    ..
                } => {
                    assert_eq!(*callee, Operand::Local(public_load.unwrap()));
                    Some(args)
                }
                _ => None,
            })
            .unwrap();
        assert_eq!(
            fast_args.last(),
            Some(&Operand::Local(public_load.unwrap()))
        );
        assert_eq!(&fast_args[..fast_args.len() - 1], slow_args.as_slice());
    }

    #[test]
    fn typed_arithmetic_direct_does_not_obtain_dynamic_guard() {
        let program = compile(
            "def target(x:int)->int:\n    return x+1\ndef caller(x:int)->int:\n    return target(x)\ncaller(5)\n",
        );
        let (target_id, _) = program
            .functions
            .iter()
            .find(|(_, f)| f.name == "target")
            .unwrap();
        let caller = program
            .functions
            .iter()
            .find(|(_, f)| f.name == "caller")
            .unwrap()
            .1;
        assert_eq!(caller.ret, MirType::I64);
        let calls: Vec<_> = caller
            .body
            .blocks
            .iter()
            .flat_map(|(_, b)| &b.stmts)
            .collect();
        assert!(calls.iter().any(|stmt| matches!(
            stmt,
            Statement::Assign { value: Rvalue::Call { callee: Callee::Fn(id), .. }, .. }
                if *id == target_id
        )));
        assert!(!calls.iter().any(|stmt| matches!(
            stmt,
            Statement::Assign {
                value: Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::IsSame),
                    ..
                },
                ..
            } | Statement::Assign {
                value: Rvalue::DynCallValue { .. },
                ..
            }
        )));
    }
}
