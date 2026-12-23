//! 内建调用的 MIR 降级：数值转换保留静态快路径，其余走运行时统一绑定。
//!
//! 从通用调用构建器拆出，不改变实参求值顺序、错误路径或 RuntimeFn ABI。

use crate::build::ty_to_mir;
use crate::expr_builder::ExprBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};
use ryupy_hir::{Builtin, CallArg};
use ryupy_ty::Ty;

impl ExprBuilder<'_> {
    // ───────────────────────── 内建函数 ─────────────────────────

    pub(crate) fn build_builtin_call(
        &mut self,
        builtin: Builtin,
        args: &[CallArg],
        call_ty: &Ty,
    ) -> Operand {
        match builtin {
            // 仅由 HIR 产生的不可变来源；不能从普通动态参数的临时槽倒推源码。
            #[cfg(feature = "native-exec-units")]
            Builtin::Dynamic("@exec-unit") => {
                if let [
                    CallArg::Positional(key),
                    target,
                    CallArg::Positional(raw),
                    tail @ ..,
                ] = args
                    && let ryupy_hir::ExprKind::Literal(ryupy_hir::Literal::Str(source)) =
                        &self.hir.functions[self.current_hir_fn].body.exprs[*key].kind
                    && matches!(&self.hir.functions[self.current_hir_fn].body.exprs[*raw].kind,
                        ryupy_hir::ExprKind::Literal(ryupy_hir::Literal::Str(original)) if source==original)
                {
                    let text = source.to_string();
                    let rest: Vec<_> = std::iter::once(target)
                        .chain(tail.iter())
                        .cloned()
                        .collect();
                    let (mut pos, names, values) = self.build_call_arrays(&rest);
                    // 对目标和命名空间的求值完全沿用普通调用路径。字符串常量自身没有副作用。
                    pos.insert(1, Operand::Const(Constant::Str(text.clone())));
                    pos.insert(0, Operand::Const(Constant::Str(text)));
                    self.runtime_call(
                        RuntimeFn::DynBuiltin,
                        vec![
                            Operand::Const(Constant::Str("@exec-unit".into())),
                            Operand::Array(pos),
                            Operand::Array(names),
                            Operand::Array(values),
                        ],
                        MirType::Dynamic,
                    )
                } else {
                    self.call_builtin_by_name("@exec-unit-refused", args)
                }
            }
            #[cfg(feature = "native-exec-units")]
            Builtin::Dynamic("@exec-owned-const")
                if args.len() == 1 && self.module_state.is_some() =>
            {
                let (mut pos, keys, vals) = self.build_call_arrays(args);
                pos.insert(
                    0,
                    Operand::Local(self.module_state.expect("已检查代码归属")),
                );
                self.runtime_call(
                    RuntimeFn::DynBuiltin,
                    vec![
                        Operand::Const(Constant::Str("@exec-owned-const".into())),
                        Operand::Array(pos),
                        Operand::Array(keys),
                        Operand::Array(vals),
                    ],
                    MirType::Dynamic,
                )
            }
            #[cfg(feature = "native-compile-units")]
            Builtin::Dynamic("@compile-unit") => {
                if let [
                    target,
                    CallArg::Positional(source),
                    CallArg::Positional(file),
                    CallArg::Positional(mode),
                ] = args
                {
                    let text = |i: ryupy_hir::ExprId| match &self.hir.functions[self.current_hir_fn]
                        .body
                        .exprs[i]
                        .kind
                    {
                        ryupy_hir::ExprKind::Literal(ryupy_hir::Literal::Str(s)) => {
                            Some(s.to_string())
                        }
                        _ => None,
                    };
                    if let (Some(source), Some(file), Some(mode)) =
                        (text(*source), text(*file), text(*mode))
                        && mode == "exec"
                    {
                        let (mut pos, keys, values) =
                            self.build_call_arrays(std::slice::from_ref(target));
                        pos.insert(0, Operand::Const(Constant::Str(source.clone())));
                        pos.extend(
                            [source, file, mode]
                                .into_iter()
                                .map(|v| Operand::Const(Constant::Str(v))),
                        );
                        return self.runtime_call(
                            RuntimeFn::DynBuiltin,
                            vec![
                                Operand::Const(Constant::Str("@compile-unit".into())),
                                Operand::Array(pos),
                                Operand::Array(keys),
                                Operand::Array(values),
                            ],
                            MirType::Dynamic,
                        );
                    }
                }
                self.call_builtin_by_name("@invalid-compile-site", args)
            }
            Builtin::Print => self.call_builtin_by_name("print", args),
            Builtin::Dynamic("locals") if self.supports_function_locals() => {
                self.build_function_locals(args)
            }
            // 只消费既有受限导入器：先读真实绑定，再按普通 callable 顺序求值和绑定。
            Builtin::Dynamic("__import__") => {
                let callable = self.default_builtin_value("__import__");
                self.call_value(callable, args)
            }
            // 推导式外层 GET_ITER：返回内部游标，避免内层 for 再次调用用户 __iter__。
            Builtin::Dynamic(".__ryupy_getiter__") if matches!(args, [CallArg::Positional(_)]) => {
                let expr = args[0].expr();
                let arg_op = self.build_expr(expr);
                let arg_ty = self.ty_of(expr);
                let op = self.coerce(arg_op, &arg_ty, &MirType::Dynamic);
                self.runtime_call(RuntimeFn::IterStart, vec![op], MirType::Dynamic)
            }
            Builtin::Dynamic(name) => self.call_builtin_by_name(name, args),
            // 只有固定单位置数值转换可用快路；其它形态必须求完所有实参再绑定。
            Builtin::Int if matches!(args, [CallArg::Positional(_)]) => {
                self.build_numeric_conversion(args, call_ty, true)
            }
            Builtin::Float if matches!(args, [CallArg::Positional(_)]) => {
                self.build_numeric_conversion(args, call_ty, false)
            }
            Builtin::Abs if matches!(args, [CallArg::Positional(_)]) => self.build_abs(args),
            Builtin::Str
                if matches!(args, [CallArg::Positional(expr)] if matches!(
                    self.ty_of(*expr), Ty::Int | Ty::Float | Ty::Bool | Ty::Str | Ty::None
                ) || matches!(
                    self.hir.functions[self.current_hir_fn].body.exprs[*expr].kind,
                    ryupy_hir::ExprKind::Literal(_)
                )) =>
            {
                // 精确旁表或不可覆写的字面量才用string返回ABI；不扩变量/Unary推断。
                let expr = args[0].expr();
                let arg_op = self.build_expr(expr);
                let arg_ty = self.ty_of(expr);
                let op = self.coerce(arg_op, &arg_ty, &MirType::Dynamic);
                let ret_ty = if self.is_dynamic_context() {
                    MirType::Dynamic
                } else {
                    MirType::Str
                };
                let dest = self.alloc_temp(ret_ty);
                self.push_stmt(Statement::Assign {
                    dest,
                    value: Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::DynStr),
                        args: vec![op],
                    },
                });
                Operand::Local(dest)
            }
            Builtin::Str => self.call_builtin_by_name("str", args),
            // 只有精确单位置参数才能走查询快路。其余形态（含无参）交真实绑定，
            // 逐项冻结参数；不能吞掉后续求值、异常或误把 *iterable 当成被查询对象。
            Builtin::Type if !matches!(args, [CallArg::Positional(_)]) => {
                let (positional, names, values) = if Self::interleaved_keywords(args) {
                    let target = self.runtime_call(
                        RuntimeFn::TypeObject,
                        vec![Operand::Const(Constant::Str("type".to_owned()))],
                        MirType::Dynamic,
                    );
                    self.callable_arrays(&target, args, None, true)
                } else {
                    self.build_type_call_arrays(args)
                };
                self.runtime_call(
                    RuntimeFn::DynBuiltin,
                    vec![
                        Operand::Const(Constant::Str("type".to_owned())),
                        Operand::Array(positional),
                        Operand::Array(names),
                        Operand::Array(values),
                    ],
                    MirType::Dynamic,
                )
            }
            Builtin::Type => {
                let expr = args[0].expr();
                let arg_op = self.build_expr(expr);
                let arg_ty = self.ty_of(expr);
                let op = self.coerce(arg_op, &arg_ty, &MirType::Dynamic);
                self.runtime_call(RuntimeFn::DynType, vec![op], MirType::Dynamic)
            }
            Builtin::Exception("KeyError") => {
                // 先读当前真实callee，再完整求实参；回调重绑仅影响下次调用。
                let callable = self.default_builtin_value("KeyError");
                self.call_value(callable, args)
            }
            Builtin::Exception("SyntaxError") => {
                // 新族也必须完整求值位置/关键字参数，不借旧MakeException吞掉定位参数。
                let callable = self.default_builtin_value("SyntaxError");
                self.call_value(callable, args)
            }
            Builtin::Exception("StopAsyncIteration") => {
                let callable = self.default_builtin_value("StopAsyncIteration");
                self.call_value(callable, args)
            }
            // 与保存别名的既有类型对象走同一调用 ABI。先取得目标，再完整求值，
            // 保留对象身份、空参数与显式 None 的区别；不能降成单个消息字符串。
            Builtin::Exception(name) if !self.trace_exception_abi => {
                let callable = self.runtime_call(
                    RuntimeFn::TypeObject,
                    vec![Operand::Const(Constant::Str(name.to_owned()))],
                    MirType::Dynamic,
                );
                self.call_value(callable, args)
            }
            // 仅旧 trace 域使用经其专有 HIR 能力证明的消息 ABI。
            Builtin::Exception(name) => {
                let mut args_ops = vec![Operand::Const(Constant::Str(name.to_owned()))];
                if let Some(arg) = args.first() {
                    let expr = arg.expr();
                    let arg_op = self.build_expr(expr);
                    let arg_ty = self.ty_of(expr);
                    args_ops.push(self.coerce(arg_op, &arg_ty, &MirType::Dynamic));
                } else {
                    args_ops.push(self.runtime_call(
                        RuntimeFn::DynNone,
                        Vec::new(),
                        MirType::Dynamic,
                    ));
                }
                self.runtime_call(RuntimeFn::MakeException, args_ops, MirType::Dynamic)
            }
            // 非快路的int形态及其它构造器的关键字调用，完整求值后交运行时绑定。
            Builtin::Int | Builtin::Float | Builtin::Abs => {
                let name = match builtin {
                    Builtin::Int => "int",
                    Builtin::Float => "float",
                    _ => "abs",
                };
                self.call_builtin_by_name(name, args)
            }
        }
    }

    pub(crate) fn call_builtin_by_name(&mut self, name: &str, args: &[CallArg]) -> Operand {
        let (positional, kw_names, kw_values) = self.build_call_arrays(args);
        self.runtime_call(
            RuntimeFn::DynBuiltin,
            vec![
                Operand::Const(Constant::Str(name.to_owned())),
                Operand::Array(positional),
                Operand::Array(kw_names),
                Operand::Array(kw_values),
            ],
            MirType::Dynamic,
        )
    }

    fn build_numeric_conversion(
        &mut self,
        args: &[CallArg],
        call_ty: &Ty,
        to_int: bool,
    ) -> Operand {
        let Some(arg) = args.first() else {
            return if to_int {
                Operand::Const(Constant::I64(0))
            } else {
                Operand::Const(Constant::F64(0.0))
            };
        };
        let expr = arg.expr();
        let arg_op = self.build_expr(expr);
        let arg_ty = self.ty_of(expr);
        if arg_ty.is_dynamic() {
            let op = self.coerce(arg_op, &arg_ty, &MirType::Dynamic);
            let rt_fn = if to_int {
                RuntimeFn::DynToInt
            } else {
                RuntimeFn::DynToFloat
            };
            return self.runtime_call(rt_fn, vec![op], MirType::Dynamic);
        }
        let result_ty = ty_to_mir(call_ty);
        match (to_int, arg_ty.clone()) {
            (true, Ty::Int) => arg_op,
            (true, Ty::Bool) => {
                let dest = self.alloc_temp(MirType::I64);
                self.push_stmt(Statement::Assign {
                    dest,
                    value: Rvalue::Cast {
                        kind: crate::mir::CastKind::BoolToI64,
                        operand: arg_op,
                    },
                });
                Operand::Local(dest)
            }
            (true, Ty::Float) => self.runtime_call(RuntimeFn::F64ToI64, vec![arg_op], MirType::I64),
            (false, Ty::Float) => arg_op,
            (false, Ty::Int | Ty::Bool) => {
                let op = if arg_ty == Ty::Bool {
                    let dest = self.alloc_temp(MirType::I64);
                    self.push_stmt(Statement::Assign {
                        dest,
                        value: Rvalue::Cast {
                            kind: crate::mir::CastKind::BoolToI64,
                            operand: arg_op,
                        },
                    });
                    Operand::Local(dest)
                } else {
                    arg_op
                };
                let dest = self.alloc_temp(MirType::F64);
                self.push_stmt(Statement::Assign {
                    dest,
                    value: Rvalue::Cast {
                        kind: crate::mir::CastKind::I64ToF64,
                        operand: op,
                    },
                });
                Operand::Local(dest)
            }
            _ => {
                let _ = result_ty;
                arg_op
            }
        }
    }

    fn build_abs(&mut self, args: &[CallArg]) -> Operand {
        let Some(arg) = args.first() else {
            return Operand::Const(Constant::I64(0));
        };
        let expr = arg.expr();
        let arg_op = self.build_expr(expr);
        let arg_ty = self.ty_of(expr);
        if arg_ty.is_dynamic() {
            let op = self.coerce(arg_op, &arg_ty, &MirType::Dynamic);
            return self.runtime_call(RuntimeFn::DynAbs, vec![op], MirType::Dynamic);
        }
        match arg_ty {
            Ty::Float => self.runtime_call(RuntimeFn::AbsF64, vec![arg_op], MirType::F64),
            _ => self.runtime_call(RuntimeFn::AbsI64, vec![arg_op], MirType::I64),
        }
    }
}
