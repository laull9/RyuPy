//! 只从真实链接后的普通模块入口取隐式环境参数和本方法委托；通用动态数组从不接收内部 state。
use crate::stackify::LowerCtx;
use crate::stackify_operands::lower_operand;
use dotnetdll::prelude::*;
use rustc_hash::FxHashMap;
use ryupy_mir::{
    Callee, Constant, FnId, LinkedProgram, LocalId, ModuleExecutionKind, Operand, RuntimeFn,
    Rvalue, Statement,
};

#[derive(Clone, Copy)]
pub(crate) struct Site {
    owner: FnId,
    state: LocalId,
    ctor: MethodRefIndex,
    call: MethodRefIndex,
}
pub(crate) fn parts(v: &Rvalue) -> Option<(&str, &Operand, &Operand, &Operand)> {
    let Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::DynBuiltin),
        args,
    } = v
    else {
        return None;
    };
    let [
        Operand::Const(Constant::Str(op)),
        Operand::Array(pos),
        Operand::Array(k),
        Operand::Array(a),
    ] = args.as_slice()
    else {
        return None;
    };
    if !k.is_empty()
        || !a.is_empty()
        || !matches!(
            op.as_str(),
            "@exec-module-unit" | "@exec-module-unit-syntax" | "@exec-module-unit-refused"
        )
    {
        return None;
    }
    let [
        token @ Operand::Const(Constant::Str(_)),
        target @ Operand::Local(_),
        raw @ Operand::Const(Constant::Str(_)),
    ] = pos.as_slice()
    else {
        return None;
    };
    Some((op, token, target, raw))
}
pub(crate) fn build(
    res: &mut Resolution<'static>,
    p: &LinkedProgram,
    rt: AssemblyRefIndex,
) -> FxHashMap<FnId, Site> {
    let mut map = FxHashMap::default();
    let mut refs = None;
    for (id, m) in p.modules.iter() {
        let f = &p.functions[m.init];
        if id == p.entry
            || m.is_package
            || m.execution != ModuleExecutionKind::InstanceGlobals
            || !f.instance_capabilities.module_top_exec
        {
            continue;
        }
        let Some(state) = f.module_state else {
            continue;
        };
        if !f.body.blocks.iter().any(|(_,b)|b.stmts.iter().any(|s|matches!(s,Statement::Assign{value,..}|Statement::Eval(value) if parts(value).is_some()))){continue}
        let (ctor,call)=*refs.get_or_insert_with(||{
            let exec:MethodType=BaseType::class(res.push_type_reference(type_ref!{RyuPy.Runtime.PyExecUnits in #rt})).into();
            let del:MethodType=BaseType::class(res.push_type_reference(type_ref!{RyuPy.Runtime.PyModuleExecute in #rt})).into();
            (res.push_method_reference(method_ref!{void @del::.ctor(object,nint)}),res.push_method_reference(method_ref!{static object @exec::ModuleTop(object,@del,string,string,object,string)}))
        });
        map.insert(
            m.init,
            Site {
                owner: m.init,
                state,
                ctor,
                call,
            },
        );
    }
    map
}
pub(crate) fn emit(v: &Rvalue, ins: &mut Vec<Instruction>, c: &LowerCtx<'_>) -> bool {
    let Some((op, token, target, source)) = parts(v) else {
        return false;
    };
    let Some(s) = c.runtime_refs.module_exec else {
        return false;
    };
    let load = |o: &Operand, ins: &mut Vec<Instruction>| {
        lower_operand(o, ins, c.param_slots, c.local_slots, c.runtime_refs)
    };
    load(&Operand::Local(s.state), ins);
    ins.extend([
        Instruction::LoadNull,
        Instruction::LoadMethodPointer(MethodSource::User(UserMethod::Definition(
            c.fn_map[&s.owner],
        ))),
        Instruction::NewObject(UserMethod::Reference(s.ctor)),
        Instruction::load_string(op),
    ]);
    for arg in [token, target, source] {
        load(arg, ins)
    }
    ins.push(Instruction::call(s.call));
    true
}
