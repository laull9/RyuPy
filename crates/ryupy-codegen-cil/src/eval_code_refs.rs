//! eval 不从同名字符串/孤立读取签发能力：闭图必须同时有真实的读取和成功冻结的 compile 站点。
use ryupy_mir::{
    Callee, Constant, LinkedProgram, ModuleExecutionKind, Operand, RuntimeFn, Rvalue, Statement,
};

pub(super) fn requested(v: &Rvalue) -> bool {
    if matches!(v,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}
        if matches!(args.as_slice(),[Operand::Const(Constant::Str(tag)),Operand::Array(pos),Operand::Array(k),Operand::Array(a)]
            if tag=="@getattr-eval-call" && k.is_empty()&&a.is_empty()&&matches!(pos.as_slice(),[Operand::Local(_),_,_]|[Operand::Local(_),_,_,_])))
    {
        return true;
    }
    matches!(v,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}
        if matches!(args.first(),Some(Operand::Const(Constant::Str(s))) if matches!(s.as_str(),"@eval-callable-value"|"@imported-eval-value")))
        && super::static_exec_refs::callable_value(v).is_some()
}
pub(super) fn admitted(p: &LinkedProgram) -> bool {
    fn sites(p: &LinkedProgram) -> impl Iterator<Item = &Rvalue> {
        p.functions.iter().flat_map(|(_, f)| {
            f.body.blocks.iter().flat_map(|(_, b)| {
                b.stmts.iter().filter_map(|s| match s {
                    Statement::Assign { value, .. } | Statement::Eval(value) => Some(value),
                    _ => None,
                })
            })
        })
    }
    if p.external_provider.is_some() || p.trace_product.is_some() || !sites(p).any(requested) {
        return false;
    }
    sites(p).any(|v| {
        let Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::DynBuiltin),
            args,
        } = v
        else {
            return false;
        };
        let [
            Operand::Const(Constant::Str(op)),
            Operand::Array(pos),
            Operand::Array(k),
            Operand::Array(a),
        ] = args.as_slice()
        else {
            return false;
        };
        let [
            Operand::Const(Constant::Str(token)),
            Operand::Local(_),
            Operand::Const(Constant::Str(_)),
            Operand::Const(Constant::Str(file)),
            Operand::Const(Constant::Str(mode)),
        ] = pos.as_slice()
        else {
            return false;
        };
        op == "@compile-unit"
            && k.is_empty()
            && a.is_empty()
            && matches!(mode.as_str(),"exec"|"eval")
            && token.parse::<u32>().ok().is_some_and(|id| {
                p.modules.iter().any(|(_, m)| {
                    matches!(m.execution,ModuleExecutionKind::CompiledExec{slot,expression,..} if slot==id && expression==(mode=="eval"))
                        && m.file == *file
                })
            })
    })
}
