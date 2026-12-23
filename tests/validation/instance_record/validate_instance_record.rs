use crate::*;

// 同块核对真实导入→写入→hook→捕获→活读。仅有同名文字或同一 CLR MethodRef 不足。
// 这条纯字段路径没有可重入基表达式，不能跳过前置动作或把任意对象传入第三槽。
pub(crate) fn valid_record_site(function: &Function, before: &[Statement], stmt: &Statement) -> bool {
    let Some(state) = function.module_state else {
        return false;
    };
    let Statement::Assign {
        dest: frame,
        value: Rvalue::Call { args, .. },
    } = stmt else {
        return false;
    };
    let [Operand::Const(Constant::Str(name)), Operand::Const(Constant::Str(qualname)),
        Operand::Local(context), Operand::Local(root)] = args.as_slice()
    else {
        return false;
    };
    if name.is_empty() || name != qualname || frame == context || frame == root
        || root == context || [*frame, *root, *context].contains(&state)
        || function.module_state_source != Some(InstanceStateSource::ModuleEntryParameter)
        || function.instance_capabilities != (ryupy_base::InstanceCapabilities {
            package_globals: true,
            direct_globals: true,
            ordinary_name_handlers: true,
            relative_from_import: true,
            ..Default::default()
        })
    {
        return false;
    }
    let [prior @ ..,
        Statement::Eval(Rvalue::Call { callee: Callee::Runtime(RuntimeFn::InstanceClassGuard), args: guard }),
        Statement::Assign { dest: captured, value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::InstanceCaptureDefinitionContext), args: capture } },
        Statement::Assign { dest: loaded, value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::InstanceLoadName), args: read } },
    ] = before else {
        return false;
    };
    let prior = match prior {
        [prefix @ .., Statement::Line(_)] => prefix,
        other => other,
    };
    let [..,
        Statement::Eval(Rvalue::Call { callee: Callee::Runtime(RuntimeFn::InstanceImportGuard), args: checked }),
        Statement::Assign { dest: imported, value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::ImportAttr), args: import } },
        Statement::Eval(Rvalue::Call { callee: Callee::Runtime(RuntimeFn::InstanceStoreName), args: write }),
    ] = prior else {
        return false;
    };
    let on_state = |args: &[Operand]| matches!(args, [Operand::Local(s)] if *s == state);
    captured == context && loaded == root
        && ![state, *context, *root, *frame].contains(imported)
        && on_state(checked) && on_state(guard) && on_state(capture)
        && matches!(import.as_slice(), [Operand::Const(Constant::Str(m)), Operand::Const(Constant::Str(k))]
            if m == "typing" && k == "NamedTuple")
        && matches!((write.as_slice(), read.as_slice()),
            ([Operand::Local(dst), Operand::Const(Constant::Str(key)), Operand::Local(value)],
             [Operand::Local(src), Operand::Const(Constant::Str(alias))])
            if *dst == state && *src == state && value == imported && key == alias)
}
