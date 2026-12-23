//! 多段 ** 在本段求值后立即合并；普通命名参数以连续组为单位。
//! 运行时只对真实 type 生效，别名和直调共享同一条路径，不按源码拼写识别。
use crate::expr_builder::ExprBuilder;
use crate::mir::{Constant, MirType, Operand, RuntimeFn};
use ryupy_hir::CallArg;

impl ExprBuilder<'_> {
    // 最后的单个 ** 由既有 binder 一次性消费，不需要跨组状态。
    pub(crate) fn interleaved_keywords(args: &[CallArg]) -> bool {
        args.windows(2)
            .any(|pair| matches!(pair[0], CallArg::DoubleStarred(_)))
    }

    pub(crate) fn callable_arrays(
        &mut self,
        callable: &Operand,
        args: &[CallArg],
        captured: Option<&Operand>,
        prepared: bool,
    ) -> (Vec<Operand>, Vec<Operand>, Vec<Operand>) {
        if !Self::interleaved_keywords(args) {
            return if prepared || args.iter().any(|arg| matches!(arg, CallArg::Starred(_))) {
                self.build_prepared_call_arrays(args)
            } else {
                self.build_call_arrays(args)
            };
        }
        // HIR 已将位置组放在所有关键字之前。即使后续实参恢复执行，也不重读已消费的映射。
        let first =
            args.partition_point(|arg| matches!(arg, CallArg::Positional(_) | CallArg::Starred(_)));
        let (positional, mut names, mut values) = self.build_type_call_arrays(&args[..first]);
        let seen = self.runtime_call(
            RuntimeFn::BeginTypeKeywords,
            vec![
                captured
                    .cloned()
                    .unwrap_or(Operand::Const(Constant::Bool(true))),
                callable.clone(),
            ],
            MirType::Dynamic,
        );
        let mut tail = &args[first..];
        while !tail.is_empty() {
            let count = tail
                .iter()
                .take_while(|arg| matches!(arg, CallArg::Keyword(..)))
                .count()
                .max(1);
            let (_, group_names, group_values) = self.build_type_call_arrays(&tail[..count]);
            for (arg, value) in tail.iter().zip(group_values) {
                let key = match arg {
                    CallArg::Keyword(name, _) => name.as_str().to_owned(),
                    _ => String::new(), // ** 标记；源码关键字标识符不可能为空。
                };
                values.push(self.runtime_call(
                    RuntimeFn::CaptureTypeKeyword,
                    vec![seen.clone(), Operand::Const(Constant::Str(key)), value],
                    MirType::Dynamic,
                ));
            }
            names.extend(group_names);
            tail = &tail[count..];
        }
        (positional, names, values)
    }
}
