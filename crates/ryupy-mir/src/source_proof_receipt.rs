//! 只封存实际已发出的源码证明站。专属代际槽独立于普通Dynamic直调owner；公开写成功即撤销。
use crate::*;
use la_arena::Arena;
use rustc_hash::{FxHashMap, FxHashSet};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
struct Capture {
    caller: FnId,
    block: BlockId,
    index: usize,
    function: FnId,
    field: GlobalId,
    local: LocalId,
    consumer: (BlockId, usize),
    forwarded: bool,
}
#[derive(Clone, Copy)]
struct Binding {
    owner: FnId,
    public: GlobalId,
    ordinary: GlobalId,
    proof: GlobalId,
    entry: FnId,
}

fn value_of(s: &Statement) -> Option<&Rvalue> {
    match s {
        Statement::Assign { value, .. } | Statement::Eval(value) => Some(value),
        _ => None,
    }
}

fn def<'a>(
    f: &'a Function,
    op: &Operand,
    block: BlockId,
    index: usize,
) -> Option<(LocalId, BlockId, usize, &'a Rvalue)> {
    let mut operand = op;
    let (mut usage, mut position) = (block, index);
    for _ in 0..16 {
        let Operand::Local(local) = operand else {
            return None;
        };
        if f.params.contains(local) {
            return None;
        }
        let mut defs = f.body.blocks.iter().flat_map(|(b, body)| {
            body.stmts
                .iter()
                .enumerate()
                .filter_map(move |(i, s)| match s {
                    Statement::Assign { dest, value } if dest == local => Some((b, i, value)),
                    _ => None,
                })
        });
        let (b, i, value) = defs.next()?;
        if defs.next().is_some()
            || !crate::validate_instance_module::context_dominates(f, *local, usage, position)
        {
            return None;
        }
        if let Rvalue::Use(next @ Operand::Local(_)) = value {
            operand = next;
            usage = b;
            position = i;
            continue;
        }
        return Some((*local, b, i, value));
    }
    None
}
fn capture(
    functions: &Arena<Function>,
    globals: &Arena<GlobalDecl>,
    fields: &FxHashMap<GlobalId, FnId>,
    here: (FnId, BlockId, usize),
    actual: &Operand,
    origin: &Operand,
    forwarded: bool,
) -> Option<Capture> {
    let (caller, block, at) = here;
    let f = &functions[caller];
    let (local, b, i, Rvalue::Use(Operand::Global(field))) = def(f, origin, block, at)? else {
        return None;
    };
    if *origin != Operand::Local(local) {
        return None;
    }
    let function = *fields.get(field)?;
    let target = &functions[function];
    let public = target.function_global?;
    let (
        _,
        _,
        _,
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::LoadName),
            args,
        },
    ) = def(f, actual, block, at)?
    else {
        return None;
    };
    if args.as_slice()
        != [
            Operand::Global(public),
            Operand::Const(Constant::Str(target.name.clone())),
        ]
        || target.core != FunctionCore::Ordinary
        || target.module_state.is_some()
        || crate::source_provenance::for_function(globals, caller).is_none()
        || crate::source_provenance::for_function(globals, caller)
            != crate::source_provenance::for_function(globals, function)
    {
        return None;
    }
    Some(Capture {
        caller,
        block: b,
        index: i,
        function,
        field: *field,
        local,
        consumer: (block, at),
        forwarded,
    })
}
fn generated_call(
    f: &Function,
    block: BlockId,
    at: usize,
    source: &Operand,
    actual: &Operand,
) -> bool {
    let Some((_, b, i, value)) = def(f, source, block, at) else {
        return false;
    };
    let target = match value {
        Rvalue::DynCallValue { callee, .. } => callee,
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::CallValue),
            args,
        } => {
            let [
                target,
                Operand::Array(_),
                Operand::Array(names),
                Operand::Array(values),
            ] = args.as_slice()
            else {
                return false;
            };
            if !names.is_empty() || !values.is_empty() {
                return false;
            }
            target
        }
        _ => return false,
    };
    matches!((def(f,target,b,i),def(f,actual,b,i)),(Some((a,..)),Some((b,..))) if a==b)
}

fn captures(
    functions: &Arena<Function>,
    globals: &Arena<GlobalDecl>,
    sealed: bool,
) -> Result<Vec<Capture>, String> {
    let fields: FxHashMap<_, _> = functions
        .iter()
        .filter_map(|(id, f)| {
            f.dynamic_origin
                .and_then(|o| {
                    if sealed {
                        o.source_proof_global
                    } else {
                        o.source_global
                    }
                })
                .map(|g| (g, id))
        })
        .collect();
    let mut result = Vec::new();
    for (caller, f) in functions.iter() {
        for (block, b) in f.body.blocks.iter() {
            for (at, s) in b.stmts.iter().enumerate() {
                let Some(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::DynBuiltin),
                    args,
                }) = value_of(s)
                else {
                    continue;
                };
                let Some(Operand::Const(Constant::Str(tag))) = args.first() else {
                    continue;
                };
                let generated = matches!(
                    tag.as_str(),
                    "@compile-generated-unit"
                        | "@compile-generated-unit-syntax"
                        | "@compile-generated-unit-refused"
                );
                let companion =
                    cfg!(feature = "native-source-companion") && tag == "@source-companion-guard";
                if !generated && !companion {
                    continue;
                }
                // 已证明源和可修改 __code__ 的旧转发实验没有联合产权合同。
                if cfg!(feature = "native-forward") {
                    return Err("生成源码receipt未准入可修改code实验".into());
                }
                let [_, Operand::Array(pos), Operand::Array(k), Operand::Array(v)] =
                    args.as_slice()
                else {
                    return Err("生成源码receipt调用形状无效".into());
                };
                if !k.is_empty() || !v.is_empty() {
                    return Err("生成源码receipt禁止关键字".into());
                }
                let here = (caller, block, at);
                if companion {
                    let [wrapper, wrapper_origin, _, source, actual, origin] = pos.as_slice()
                    else {
                        return Err("伴生receipt参数错误".into());
                    };
                    if !generated_call(f, block, at, source, actual) {
                        return Err("伴生receipt缺少实际生成调用".into());
                    }
                    for (a, o, forward) in
                        [(wrapper, wrapper_origin, false), (actual, origin, true)]
                    {
                        result.push(
                            capture(functions, globals, &fields, here, a, o, forward)
                                .ok_or("伴生receipt缺少真实公开/私有捕获")?,
                        );
                    }
                    continue;
                }
                let [_, _, _, _, _, source, actual, origin] = pos.as_slice() else {
                    return Err("生成源码receipt参数错误".into());
                };
                #[cfg(feature = "native-source-companion")]
                if let FunctionCore::SourceProofCompanion {
                    source: arg,
                    actual_generator,
                    origin_generator,
                    ..
                } = f.core
                {
                    if *source != Operand::Local(arg)
                        || *actual != Operand::Local(actual_generator)
                        || *origin != Operand::Local(origin_generator)
                    {
                        return Err("伴生编译站缺少真实receipt参数".into());
                    }
                    continue;
                }
                if !generated_call(f, block, at, source, actual) {
                    return Err("生成源码receipt缺少实际生成调用".into());
                }
                result.push(
                    capture(functions, globals, &fields, here, actual, origin, false)
                        .ok_or("生成源码receipt缺少真实公开/私有捕获")?,
                );
            }
        }
    }
    Ok(result)
}

fn binding(functions: &Arena<Function>, globals: &Arena<GlobalDecl>, id: FnId) -> Option<Binding> {
    let f = &functions[id];
    let o = f.dynamic_origin?;
    let table = crate::source_provenance::for_function(globals, id)?;
    let GlobalStorage::CodeSource {
        entry,
        legacy_entry: Some(_),
        ..
    } = &globals[table].storage
    else {
        return None;
    };
    if f.core != FunctionCore::Ordinary || f.env.is_some() || f.module_state.is_some() {
        return None;
    }
    Some(Binding {
        owner: id,
        public: f.function_global?,
        ordinary: o.source_global?,
        proof: o.source_proof_global?,
        entry: *entry,
    })
}
fn publication(prev: Option<&Statement>, bind: Binding, value: &Operand) -> bool {
    matches!(prev,Some(Statement::SetGlobal{dest,value:v}) if *dest==bind.ordinary&&v==value&&matches!(v,Operand::Local(_)))
}
fn clear(bind: Binding) -> Statement {
    Statement::SetGlobal {
        dest: bind.proof,
        value: Operand::Const(Constant::Null),
    }
}
fn mirror(prev: Option<&Statement>, bind: Binding, value: &Operand) -> Statement {
    if publication(prev, bind, value) {
        Statement::SetGlobal {
            dest: bind.proof,
            value: value.clone(),
        }
    } else {
        clear(bind)
    }
}

/// 封存真实已生成站，而非预分配全部普通函数。失败时不给当前编译产物任何证据。
fn seal(p: &mut Program) -> Result<(), String> {
    let uses = captures(&p.functions, &p.globals, false)?;
    if uses.is_empty() {
        return Ok(());
    }
    let mut selected: Vec<_> = uses.iter().map(|c| c.function).collect();
    selected.sort_by_key(|id| id.into_raw().into_u32());
    selected.dedup();
    let mut bindings = Vec::new();
    for id in selected {
        let field = p.globals.alloc(GlobalDecl {
            storage: GlobalStorage::LegacyStatic,
            name: format!("__source_receipt_{}", id.into_raw().into_u32()),
            ty: MirType::Dynamic,
        });
        p.functions[id]
            .dynamic_origin
            .as_mut()
            .ok_or("生成源码receipt缺少真实Dynamic owner")?
            .source_proof_global = Some(field);
        let bind =
            binding(&p.functions, &p.globals, id).ok_or("生成源码receipt缺少真实普通定义")?;
        if bind.entry != p.entry {
            return Err("生成源码receipt不属于本源码入口".into());
        }
        bindings.push(bind);
    }
    let by_function: FxHashMap<_, _> = bindings.iter().map(|b| (b.owner, *b)).collect();
    let by_public: FxHashMap<_, _> = bindings.iter().map(|b| (b.public, *b)).collect();
    let mut rewritten = FxHashSet::default();
    for c in uses {
        if !rewritten.insert((c.caller, c.block, c.index, c.field)) {
            continue;
        }
        let Statement::Assign {
            value: Rvalue::Use(Operand::Global(field)),
            ..
        } = &mut p.functions[c.caller].body.blocks[c.block].stmts[c.index]
        else {
            return Err("生成源码receipt capture被替换".into());
        };
        if *field != c.field {
            return Err("生成源码receipt capture不一致".into());
        }
        *field = by_function[&c.function].proof;
    }
    for (_, f) in p.functions.iter_mut() {
        for (_, b) in f.body.blocks.iter_mut() {
            let original = std::mem::take(&mut b.stmts);
            let mut next = Vec::with_capacity(original.len());
            for s in original {
                let extra = match &s {
                    Statement::SetGlobal { dest, value } => by_public
                        .get(dest)
                        .map(|bind| mirror(next.last(), *bind, value)),
                    _ => None,
                };
                next.push(s);
                next.extend(extra);
            }
            b.stmts = next;
        }
    }
    let root = p.functions[p.entry].body.entry;
    p.functions[p.entry].body.blocks[root]
        .stmts
        .splice(0..0, bindings.into_iter().map(clear));
    Ok(())
}

pub(crate) fn seal_with_diagnostics(
    p: &mut Program,
    hir: &ryupy_hir::Module,
    diagnostics: &mut Vec<ryupy_base::Diagnostic>,
) {
    if let Err(error) = seal(p) {
        diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(hir.file, hir.functions[hir.main].range),
                error,
            )
            .with_code("E0305"),
        );
    }
}

#[path = "source_proof_receipt_validate.rs"]
mod validation;
pub(crate) use validation::validate;
