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
    top: Option<MethodRefIndex>,
    #[cfg(feature = "native-compile-units")]
    alias_store: Option<MethodRefIndex>,
    #[cfg(feature = "native-compile-units")]
    alias_read: Option<MethodRefIndex>,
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
#[cfg(feature = "native-compile-units")]
pub(crate) fn alias_parts(v: &Rvalue) -> Option<(&str, &[Operand])> {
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
    if !k.is_empty() || !a.is_empty() {
        return None;
    }
    match (op.as_str(), pos.as_slice()) {
        (
            "@persistent-alias-store",
            [
                Operand::Local(_),
                Operand::Const(Constant::Str(_)),
                Operand::Const(Constant::Str(_)),
            ],
        )
        | (
            "@persistent-alias-read",
            [
                Operand::Const(Constant::Str(_)),
                Operand::Const(Constant::Str(_)),
            ],
        ) => Some((op, pos)),
        _ => None,
    }
}

pub(crate) fn build(
    res: &mut Resolution<'static>,
    p: &LinkedProgram,
    rt: AssemblyRefIndex,
) -> FxHashMap<FnId, Site> {
    let mut map = FxHashMap::default();
    let mut ctor = None;
    let mut delegate: Option<MethodType> = None;
    let mut top = None;
    #[cfg(feature = "native-compile-units")]
    let mut alias_store = None;
    #[cfg(feature = "native-compile-units")]
    let mut alias_read = None;
    for (id, m) in p.modules.iter() {
        let root = &p.functions[m.init];
        if id == p.entry
            || m.is_package
            || m.execution != ModuleExecutionKind::InstanceGlobals
            || !root.instance_capabilities.module_top_exec
        {
            continue;
        }
        let owned = vec![m.init];
        #[cfg(feature = "native-compile-units")]
        let owned = {
            let mut owned = owned;
            for (_, g) in p.globals.iter() {
                if let ryupy_mir::GlobalStorage::CodeSource {
                    entry, functions, ..
                } = &g.storage
                    && *entry == m.init
                {
                    owned.extend(functions.iter().copied().filter(|id| *id != m.init));
                }
            }
            owned
        };
        for fid in owned {
            let f = &p.functions[fid];
            let Some(state) = f.module_state else {
                continue;
            };
            let sites = || {
                f.body.blocks.iter().flat_map(|(_, b)| {
                    b.stmts.iter().filter_map(|s| match s {
                        Statement::Assign { value, .. } | Statement::Eval(value) => Some(value),
                        _ => None,
                    })
                })
            };
            let implicit = fid == m.init && sites().any(|v| parts(v).is_some());
            #[cfg(feature = "native-compile-units")]
            let store = fid == m.init
                && sites()
                    .any(|v| alias_parts(v).is_some_and(|(op, _)| op == "@persistent-alias-store"));
            #[cfg(feature = "native-compile-units")]
            let read = sites()
                .any(|v| alias_parts(v).is_some_and(|(op, _)| op == "@persistent-alias-read"));
            #[cfg(not(feature = "native-compile-units"))]
            let (store, read) = (false, false);
            if !implicit && !store && !read {
                continue;
            }
            let del: MethodType = delegate
                .get_or_insert_with(|| {
                    BaseType::class(
                        res.push_type_reference(type_ref! {RyuPy.Runtime.PyModuleExecute in #rt}),
                    )
                    .into()
                })
                .clone();
            let ctor = *ctor.get_or_insert_with(|| {
                res.push_method_reference(method_ref! {void @del::.ctor(object,nint)})
            });
            let top = if implicit {
                Some(*top.get_or_insert_with(||{
                    let ty:MethodType=BaseType::class(res.push_type_reference(type_ref!{RyuPy.Runtime.PyExecUnits in #rt})).into();
                    res.push_method_reference(method_ref!{static object @ty::ModuleTop(object,@del,string,string,object,string)})
                }))
            } else {
                None
            };
            #[cfg(feature = "native-compile-units")]
            let store = if store {
                Some(*alias_store.get_or_insert_with(|| {
                    let ty: MethodType = BaseType::class(res.push_type_reference(
                        type_ref! {RyuPy.Runtime.PyPersistentBuiltinAlias in #rt},
                    ))
                    .into();
                    res.push_method_reference(
                        method_ref! {static object @ty::Store(object,@del,object,string,string)},
                    )
                }))
            } else {
                None
            };
            #[cfg(feature = "native-compile-units")]
            let read = if read {
                Some(*alias_read.get_or_insert_with(|| {
                    let ty: MethodType = BaseType::class(res.push_type_reference(
                        type_ref! {RyuPy.Runtime.PyPersistentBuiltinAlias in #rt},
                    ))
                    .into();
                    res.push_method_reference(
                        method_ref! {static object @ty::Read(object,@del,string,string)},
                    )
                }))
            } else {
                None
            };
            map.insert(
                fid,
                Site {
                    owner: m.init,
                    state,
                    ctor,
                    top,
                    #[cfg(feature = "native-compile-units")]
                    alias_store: store,
                    #[cfg(feature = "native-compile-units")]
                    alias_read: read,
                },
            );
        }
    }
    map
}
fn origin(s: Site, ins: &mut Vec<Instruction>, c: &LowerCtx<'_>) {
    lower_operand(
        &Operand::Local(s.state),
        ins,
        c.param_slots,
        c.local_slots,
        c.runtime_refs,
    );
    ins.extend([
        Instruction::LoadNull,
        Instruction::LoadMethodPointer(MethodSource::User(UserMethod::Definition(
            c.fn_map[&s.owner],
        ))),
        Instruction::NewObject(UserMethod::Reference(s.ctor)),
    ]);
}
pub(crate) fn emit(v: &Rvalue, ins: &mut Vec<Instruction>, c: &LowerCtx<'_>) -> bool {
    let Some(s) = c.runtime_refs.module_exec else {
        return false;
    };
    let load = |o: &Operand, ins: &mut Vec<Instruction>| {
        lower_operand(o, ins, c.param_slots, c.local_slots, c.runtime_refs)
    };
    if let Some((op, token, target, source)) = parts(v)
        && let Some(top) = s.top
    {
        origin(s, ins, c);
        ins.push(Instruction::load_string(op));
        for arg in [token, target, source] {
            load(arg, ins)
        }
        ins.push(Instruction::call(top));
        return true;
    }
    #[cfg(feature = "native-compile-units")]
    if let Some((op, args)) = alias_parts(v) {
        let method = if op == "@persistent-alias-store" {
            s.alias_store
        } else {
            s.alias_read
        };
        if let Some(method) = method {
            origin(s, ins, c);
            for arg in args {
                load(arg, ins)
            }
            ins.push(Instruction::call(method));
            return true;
        }
    }
    false
}
