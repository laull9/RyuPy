//! 有限生成来源的真实调用降级。只在已证明普通FuncId的实际公开callable/私有origin槽同时存在时
//! 签发编译器私有调用；生成函数仍调用一次，声明的副作用、异常及替代compile完全保留。
use crate::expr_builder::ExprBuilder;
use crate::mir::{Constant, MirType, Operand, RuntimeFn};
use crate::source_generator_proof;
use ryupy_hir::{CallArg, ExprKind, Literal};

impl ExprBuilder<'_> {
    pub(crate) fn build_source_generator_compile(&mut self, args: &[CallArg]) -> Operand {
        let [
            target,
            CallArg::Positional(source),
            CallArg::Positional(filename),
            CallArg::Positional(mode),
        ] = args
        else {
            return self.call_builtin_by_name("@invalid-compile-site", args);
        };
        let body = &self.hir.functions[self.current_hir_fn].body;
        let file = match &body.exprs[*filename].kind {
            ExprKind::Literal(Literal::Str(file))
                if !file.is_empty()
                    && file.len() <= 1024
                    && file.bytes().all(|b| (32..127).contains(&b)) =>
            {
                file.to_string()
            }
            _ => return self.ordinary_source_candidate(args),
        };
        if self.types.generic.is_some()
            || self.module_state.is_some()
            || self.trace_exception_abi
            || !matches!(&body.exprs[*mode].kind, ExprKind::Literal(Literal::Str(value)) if value.as_ref()=="exec")
        {
            return self.ordinary_source_candidate(args);
        }
        let Some(plan) = source_generator_proof::prove(self.hir, self.current_hir_fn, *source)
        else {
            return self.ordinary_source_candidate(args);
        };
        let (Some(public), Some(private)) = (
            self.fn_globals.get(&plan.function).copied(),
            self.fn_sources.get(&plan.function).copied(),
        ) else {
            return self.ordinary_source_candidate(args);
        };

        // 保原求值顺序：compile目标先冻结，随后实际生成目标与本次私有definition instance。
        let (targets, _, _) = self.build_call_arrays(std::slice::from_ref(target));
        let [target] = targets.as_slice() else {
            return self.call_builtin_by_name("@invalid-compile-site", args);
        };
        let target = self.snapshot_argument(target.clone());
        let name = self.hir.functions[plan.function].name.as_str().to_owned();
        let actual = self.runtime_call(
            RuntimeFn::LoadName,
            vec![Operand::Global(public), Operand::Const(Constant::Str(name))],
            MirType::Dynamic,
        );
        let actual = self.snapshot_argument(actual);
        // 私有origin缺失只令证据失效，不能因读取隐藏槽而抢先阻止真实替代generator调用。
        let expected = self.snapshot_argument(Operand::Global(private));
        let source = self.call_value(actual.clone(), &plan.arguments);
        let literal = |value| Operand::Const(Constant::Str(value));
        self.runtime_call(
            RuntimeFn::DynBuiltin,
            vec![
                literal("@compile-generated-unit".into()),
                Operand::Array(vec![
                    literal(plan.text.clone()),
                    target,
                    literal(plan.text),
                    literal(file),
                    literal("exec".into()),
                    source,
                    actual,
                    expected,
                ]),
                Operand::Array(vec![]),
                Operand::Array(vec![]),
            ],
            MirType::Dynamic,
        )
    }

    fn ordinary_source_candidate(&mut self, args: &[CallArg]) -> Operand {
        let Some((target, rest)) = args.split_first() else {
            return self.call_builtin_by_name("@invalid-compile-site", args);
        };
        let (pos, _, _) = self.build_call_arrays(std::slice::from_ref(target));
        let [actual] = pos.as_slice() else {
            return self.call_builtin_by_name("@invalid-compile-site", args);
        };
        // 候选证明失败并非Python调用失败：按普通实际callable走原参数顺序与绑定。
        self.call_value(actual.clone(), rest)
    }
}
