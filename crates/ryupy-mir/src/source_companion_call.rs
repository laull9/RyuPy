//! 普通wrapper私有受证调用：冻结真实callee、按原序求值source与其余实参；失败执行原callable。
//! 伴生体仍以canonical实际owner记录帧，每次实际compile沿旧code-object构建，绝不缓存业务结果。
use crate::build::ty_to_mir;
use crate::expr_builder::ExprBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement, Terminator};
use crate::source_companion_plan::Plan;
use ryupy_hir::{CallArg, ExprId, FuncId};
use ryupy_ty::Ty;

impl ExprBuilder<'_> {
    pub(crate) fn source_companion_call(
        &mut self,
        callee: ExprId,
        args: &[CallArg],
        site: ExprId,
    ) -> Option<Operand> {
        if let Some((plan, actual, origin)) = self.companion_body
            && plan.compile_site == site
        {
            // 编译站点由计划精确认证；动态factory正常求值，源参数读不可逃逸/改绑且不需要转换。
            let target = self.build_expr(callee);
            let target = self.coerce(target, &self.ty_of(callee), &MirType::Dynamic);
            let target = self.snapshot_argument(target);
            let source = Operand::Local(self.local_map[&plan.source]);
            let value = self.runtime_call(
                RuntimeFn::DynBuiltin,
                vec![
                    Operand::Const(Constant::Str("@compile-generated-unit".into())),
                    Operand::Array(vec![
                        Operand::Const(Constant::Str(plan.text.clone())),
                        target,
                        Operand::Const(Constant::Str(plan.text.clone())),
                        Operand::Const(Constant::Str(plan.filename.clone())),
                        Operand::Const(Constant::Str("exec".into())),
                        source,
                        Operand::Local(actual),
                        Operand::Local(origin),
                    ]),
                    Operand::Array(vec![]),
                    Operand::Array(vec![]),
                ],
                MirType::Dynamic,
            );
            return Some(value);
        }
        let plan = self
            .companion_calls?
            .calls
            .get(&(self.current_hir_fn, site))?
            .clone();
        self.emit_companion(&plan, args, site)
    }

    fn capture_companion_target(&mut self, function: FuncId) -> Option<(Operand, Operand)> {
        let public = *self.fn_globals.get(&function)?;
        let private = *self.fn_sources.get(&function)?;
        let name = self.hir.functions[function].name.as_str().to_owned();
        let actual = self.runtime_call(
            RuntimeFn::LoadName,
            vec![Operand::Global(public), Operand::Const(Constant::Str(name))],
            MirType::Dynamic,
        );
        let actual = self.snapshot_argument(actual);
        // 私有槽缺失只取消受证资格；不能抢先阻止已冻结的真实替代对象。
        let origin = self.snapshot_argument(Operand::Global(private));
        Some((actual, origin))
    }

    fn emit_companion(&mut self, plan: &Plan, args: &[CallArg], site: ExprId) -> Option<Operand> {
        // 所有准入检查先于求值；计划是不可变HIR快照，失败不能重放已求实参。
        if self.types.generic.is_some()
            || self.module_state.is_some()
            || self.trace_exception_abi
            || !self.fn_globals.contains_key(&plan.wrapper)
            || !self.fn_sources.contains_key(&plan.wrapper)
            || !self.fn_globals.contains_key(&plan.generator)
            || !self.fn_sources.contains_key(&plan.generator)
            || args.is_empty()
            || args.iter().any(|a| !matches!(a, CallArg::Positional(_)))
        {
            return None;
        }
        let (wrapper, wrapper_origin) = self
            .capture_companion_target(plan.wrapper)
            .expect("checked wrapper source");
        let (generator, generator_origin) = self
            .capture_companion_target(plan.generator)
            .expect("checked generator source");
        let source = self.call_value(generator.clone(), &plan.generator_arguments);
        let source = self.snapshot_argument(source);
        let mut values = vec![source.clone()];
        for arg in &args[1..] {
            let id = arg.expr();
            let value = self.build_expr(id);
            let value = self.coerce(value, &self.ty_of(id), &MirType::Dynamic);
            values.push(self.snapshot_argument(value));
        }
        let guard = self.runtime_call(
            RuntimeFn::DynBuiltin,
            vec![
                Operand::Const(Constant::Str("@source-companion-guard".into())),
                Operand::Array(vec![
                    wrapper.clone(),
                    wrapper_origin,
                    Operand::Const(Constant::Str(plan.text.clone())),
                    source,
                    generator.clone(),
                    generator_origin.clone(),
                ]),
                Operand::Array(vec![]),
                Operand::Array(vec![]),
            ],
            MirType::Dynamic,
        );
        let condition = self.to_bool_operand(guard, &Ty::Dynamic);
        let result = self.alloc_temp(MirType::Dynamic);
        let yes = self.new_block();
        let no = self.new_block();
        let join = self.new_block();
        self.blocks[*self.current_bb].terminator = Terminator::Branch {
            cond: condition,
            then_: yes,
            else_: no,
        };
        *self.current_bb = yes;
        let mut certified = values.clone();
        certified.extend([generator, generator_origin, wrapper.clone()]);
        self.push_stmt(Statement::Assign {
            dest: result,
            value: Rvalue::Call {
                callee: Callee::Fn(plan.variant),
                args: certified,
            },
        });
        self.blocks[*self.current_bb].terminator = Terminator::Goto(join);
        *self.current_bb = no;
        self.push_stmt(Statement::Assign {
            dest: result,
            value: Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::CallValue),
                args: vec![
                    wrapper,
                    Operand::Array(values),
                    Operand::Array(vec![]),
                    Operand::Array(vec![]),
                ],
            },
        });
        self.blocks[*self.current_bb].terminator = Terminator::Goto(join);
        *self.current_bb = join;
        Some(self.coerce(
            Operand::Local(result),
            &Ty::Dynamic,
            &ty_to_mir(&self.ty_of(site)),
        ))
    }
}
