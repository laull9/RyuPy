//! 普通Legacy公开函数直调：真实公共槽先冻结，私有定义只用来验证快路径。
//! 参数按源序求值且各一次；替代函数仍按原实参运行时绑定，不沿旧定义的签名。
use crate::expr_builder::ExprBuilder;
use crate::mir::*;
use ryupy_hir::call_binding_shape::{BindPlan, eligible_direct_caller};
use ryupy_hir::{CallArg, FuncId};
use ryupy_ty::{FuncMode, Ty};

impl ExprBuilder<'_> {
    pub(crate) fn call_public_dynamic(
        &mut self,
        function: FuncId,
        args: &[CallArg],
        plan: &BindPlan,
        result_ty: &Ty,
    ) -> Operand {
        if !self.public_dynamic_candidate(function, result_ty) {
            self.diagnostics.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(self.hir.file, ryupy_base::TextRange::default()),
                    "可变公开函数未降低到真实动态签名或缺少实际字段",
                )
                .with_code("E0100"),
            );
            return self.none_value();
        }
        if !eligible_direct_caller(&self.hir.functions[self.current_hir_fn]) {
            return self.call_published_function(function, args, result_ty);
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
        if let Some(calls) = self.frozen_callable_calls.as_deref_mut() {
            calls.insert(self.fn_map[&function]);
        }
        Operand::Local(result)
    }

    fn public_dynamic_candidate(&self, function: FuncId, result_ty: &Ty) -> bool {
        let target = &self.hir.functions[function];
        // 只处理实际Legacy普通公开顶层槽。外来薄桥/实例/closure及Static结果本轮不扩大。
        if self.hir.info.instance_globals
            || self.hir.info.stock_thin_functions
            || self.hir.info.foreign_class_construction
            || self.hir.info.introspection_profile
            || self.hir.legacy_facade
            || !eligible_direct_caller(target)
            || self.types.mode(function) != FuncMode::Dynamic
            || !matches!(result_ty, Ty::Dynamic)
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
