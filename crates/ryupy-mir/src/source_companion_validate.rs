//! 同源私有伴生体只允许一条经过真实捕获的CFG调用边。
//! 校验在MIR优化前后均运行，对不满足完整证明的内部编译产物明确拒绝。
use crate::*;
use la_arena::Arena;

fn function_at(functions: &Arena<Function>, id: FnId) -> Option<&Function> {
    functions
        .iter()
        .find_map(|(actual, f)| (actual == id).then_some(f))
}
fn value_of(s: &Statement) -> Option<&Rvalue> {
    match s {
        Statement::Assign { value, .. } | Statement::Eval(value) => Some(value),
        _ => None,
    }
}
fn tagged<'a>(v: &'a Rvalue, name: &str) -> Option<&'a [Operand]> {
    if let Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::DynBuiltin),
        args,
    } = v
        && let [
            Operand::Const(Constant::Str(op)),
            Operand::Array(pos),
            Operand::Array(kw),
            Operand::Array(vals),
        ] = args.as_slice()
        && op == name
        && kw.is_empty()
        && vals.is_empty()
    {
        Some(pos)
    } else {
        None
    }
}

fn generated(v: &Rvalue) -> Option<&[Operand]> {
    [
        "@compile-generated-unit",
        "@compile-generated-unit-syntax",
        "@compile-generated-unit-refused",
    ]
    .into_iter()
    .find_map(|op| tagged(v, op))
}

// 唯一定义、真实支配且仅允许Local拷贝别名；绝不将两个独立读取视为同一捕获。
fn definition<'a>(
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
        let (b, i, v) = defs.next()?;
        if defs.next().is_some()
            || !crate::validate_instance_module::context_dominates(f, *local, usage, position)
        {
            return None;
        }
        if let Rvalue::Use(next @ Operand::Local(_)) = v {
            operand = next;
            usage = b;
            position = i;
            continue;
        }
        return Some((*local, b, i, v));
    }
    None
}

fn same(f: &Function, a: &Operand, b: &Operand, block: BlockId, index: usize) -> bool {
    match (
        definition(f, a, block, index),
        definition(f, b, block, index),
    ) {
        (Some((x, ..)), Some((y, ..))) => x == y,
        _ if a == b => match a {
            Operand::Const(_) => true,
            Operand::Local(local) => {
                let writes = f
                    .body
                    .blocks
                    .iter()
                    .flat_map(|(_, b)| b.stmts.iter())
                    .filter(|s| matches!(s,Statement::Assign{dest,..} if dest==local))
                    .count();
                if f.params.contains(local) {
                    writes == 0
                } else {
                    writes == 1
                        && crate::validate_instance_module::context_dominates(
                            f, *local, block, index,
                        )
                }
            }
            _ => false,
        },
        _ => false,
    }
}
fn capture(
    f: &Function,
    actual: &Operand,
    origin: &Operand,
    source: &Function,
    block: BlockId,
    index: usize,
) -> bool {
    let (Some(public), Some(private)) = (
        source.function_global,
        source.dynamic_origin.and_then(|o| o.source_proof_global),
    ) else {
        return false;
    };
    matches!(definition(f,actual,block,index),Some((_,_,_,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::LoadName),args}))
        if args.as_slice()==[Operand::Global(public),Operand::Const(Constant::Str(source.name.clone()))])
        && matches!(definition(f,origin,block,index),Some((_,_,_,Rvalue::Use(Operand::Global(g)))) if *g==private)
}
fn variant_recipe(
    function: &Function,
    source: LocalId,
    actual: LocalId,
    origin: LocalId,
) -> Option<&Operand> {
    let mut found = None;
    for (_, b) in function.body.blocks.iter() {
        for stmt in &b.stmts {
            let reads = crate::local_access::statement_reads(stmt);
            if matches!(stmt,Statement::Assign{dest,..} if [source,actual,origin].contains(dest)) {
                return None;
            }
            if let Some(args) = value_of(stmt).and_then(generated) {
                let [
                    _,
                    Operand::Local(_),
                    text @ Operand::Const(Constant::Str(_)),
                    Operand::Const(Constant::Str(_)),
                    Operand::Const(Constant::Str(mode)),
                    s,
                    a,
                    o,
                ] = args
                else {
                    return None;
                };
                if mode != "exec"
                    || *s != Operand::Local(source)
                    || *a != Operand::Local(actual)
                    || *o != Operand::Local(origin)
                    || found.replace(text).is_some()
                {
                    return None;
                }
            } else if reads.contains(&source) || reads.contains(&actual) || reads.contains(&origin)
            {
                return None;
            }
        }
        let reads = crate::local_access::terminator_reads(&b.terminator);
        if reads.contains(&source) || reads.contains(&actual) || reads.contains(&origin) {
            return None;
        }
    }
    found
}

fn guarded_edge(
    f: &Function,
    target: FnId,
    canonical: &Function,
    generator: &Function,
    recipe: &Operand,
    n: usize,
) -> bool {
    // 首切不接受EH、任意附加CFG入口或循环中的私有消费。
    if !f.body.regions.is_empty() {
        return false;
    }
    let mut calls = f.body.blocks.iter().flat_map(|(b, body)| {
        body.stmts
            .iter()
            .enumerate()
            .filter_map(move |(i, s)| match s {
                Statement::Assign {
                    dest,
                    value:
                        Rvalue::Call {
                            callee: Callee::Fn(t),
                            args,
                        },
                } if *t == target => Some((b, i, *dest, args)),
                _ => None,
            })
    });
    let Some((yes, call_index, dest, args)) = calls.next() else {
        return false;
    };
    if calls.next().is_some() || args.len() != n + 3 || n == 0 || yes == f.body.entry {
        return false;
    }
    let mut pred = f.body.blocks.iter().filter(|(_, b)| match b.terminator {
        Terminator::Branch { then_, else_, .. } => then_ == yes || else_ == yes,
        Terminator::Goto(t) => t == yes,
        _ => false,
    });
    let Some((guard_block, parent)) = pred.next() else {
        return false;
    };
    if pred.next().is_some() {
        return false;
    }
    let Terminator::Branch {
        cond,
        then_,
        else_: no,
    } = &parent.terminator
    else {
        return false;
    };
    if *then_ != yes || *no == yes {
        return false;
    }
    let Some((_, truth_b, truth_i, truth)) = definition(f, cond, guard_block, parent.stmts.len())
    else {
        return false;
    };
    let guard_operand = match truth {
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::DynTruthy),
            args,
        } if args.len() == 1 => &args[0],
        Rvalue::DynTruthy { value } => value,
        _ => return false,
    };
    let Some((_, gb, gi, guard)) = definition(f, guard_operand, truth_b, truth_i) else {
        return false;
    };
    let Some(
        [
            wrapper,
            wrapper_origin,
            expected,
            source,
            actual_gen,
            origin_gen,
        ],
    ) = tagged(guard, "@source-companion-guard")
    else {
        return false;
    };
    if expected != recipe
        || !capture(f, wrapper, wrapper_origin, canonical, gb, gi)
        || !capture(f, actual_gen, origin_gen, generator, gb, gi)
    {
        return false;
    }
    let Some((_, sb, si, Rvalue::DynCallValue { callee, .. })) = definition(f, source, gb, gi)
    else {
        return false;
    };
    if !same(f, callee, actual_gen, sb, si)
        || !same(f, &args[0], source, yes, call_index)
        || !same(f, &args[n], actual_gen, yes, call_index)
        || !same(f, &args[n + 1], origin_gen, yes, call_index)
        || !same(f, &args[n + 2], wrapper, yes, call_index)
    {
        return false;
    }
    let Some(alternative) = f
        .body
        .blocks
        .iter()
        .find_map(|(id, b)| (id == *no).then_some(b))
    else {
        return false;
    };
    let mut fallbacks = alternative
        .stmts
        .iter()
        .enumerate()
        .filter_map(|(i, s)| match s {
            Statement::Assign {
                dest: d,
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::CallValue),
                        args,
                    },
            } if *d == dest => Some((i, args)),
            _ => None,
        });
    let Some((i, other)) = fallbacks.next() else {
        return false;
    };
    if fallbacks.next().is_some() {
        return false;
    }
    let [
        other_wrapper,
        Operand::Array(values),
        Operand::Array(kw),
        Operand::Array(vals),
    ] = other.as_slice()
    else {
        return false;
    };
    kw.is_empty()
        && vals.is_empty()
        && values.len() == n
        && same(f, other_wrapper, wrapper, *no, i)
        && values
            .iter()
            .zip(&args[..n])
            .all(|(a, b)| same(f, a, b, *no, i))
}
pub(crate) fn validate(
    functions: &Arena<Function>,
    globals: &Arena<GlobalDecl>,
    errors: &mut Vec<String>,
) {
    let mut variants = 0;
    for (id, f) in functions.iter() {
        let FunctionCore::SourceProofCompanion {
            canonical,
            caller,
            generator,
            source,
            actual_generator,
            origin_generator,
        } = f.core
        else {
            continue;
        };
        variants += 1;
        let valid = (|| {
            let (canonical_f, caller_f, generator_f) = (
                function_at(functions, canonical)?,
                function_at(functions, caller)?,
                function_at(functions, generator)?,
            );
            let p = f.param_meta.len();
            if [canonical, caller, generator].contains(&id)
                || canonical == caller
                || canonical == generator
                || caller == generator
                || [canonical_f, caller_f, generator_f].iter().any(|v| {
                    v.core != FunctionCore::Ordinary
                        || v.function_global.is_none()
                        || v.dynamic_origin.is_none_or(|o| o.source_global.is_none())
                        || v.env.is_some()
                        || v.module_state.is_some()
                })
                || crate::source_provenance::for_function(globals, id).is_none()
                || [canonical, caller, generator].iter().any(|peer| {
                    crate::source_provenance::for_function(globals, *peer)
                        != crate::source_provenance::for_function(globals, id)
                })
                || f.name != canonical_f.name
                || f.definition != canonical_f.definition
                || f.source_file != canonical_f.source_file
                || f.param_meta != canonical_f.param_meta
                || p == 0
                || f.params.len() != p + 3
                || f.params
                    .iter()
                    .copied()
                    .collect::<rustc_hash::FxHashSet<_>>()
                    .len()
                    != f.params.len()
                || f.params[0] != source
                || f.params[p] != actual_generator
                || f.params[p + 1] != origin_generator
                || f.dynamic_origin
                    .is_none_or(|o| o.source_global.is_some() || o.owner != f.params[p + 2])
                || f.function_global.is_some()
                || f.signature_global.is_some()
                || f.defaults_global.is_some()
                || f.specialization_identity_global.is_some()
                || f.env.is_some()
                || f.module_state.is_some()
                || f.ret != MirType::Dynamic
                || f.params.iter().any(|local| {
                    !f.body
                        .locals
                        .iter()
                        .any(|(id, l)| id == *local && l.ty == MirType::Dynamic && !l.is_cell)
                })
                || f.param_meta.iter().any(|m| {
                    m.ty != MirType::Dynamic
                        || m.has_default
                        || matches!(m.kind, ParamKind::VarPositional | ParamKind::VarKeyword)
                })
            {
                return None;
            }
            let recipe = variant_recipe(f, source, actual_generator, origin_generator)?;
            let sites = functions
                .iter()
                .flat_map(|(owner, v)| {
                    v.body.blocks.iter().flat_map(move |(_, b)| {
                        b.stmts.iter().filter_map(move |s| match value_of(s) {
                            Some(Rvalue::Call {
                                callee: Callee::Fn(t),
                                ..
                            }) if *t == id => Some(owner),
                            _ => None,
                        })
                    })
                })
                .collect::<Vec<_>>();
            (sites == [caller] && guarded_edge(caller_f, id, canonical_f, generator_f, recipe, p))
                .then_some(())
        })()
        .is_some();
        if !valid {
            errors.push(format!(
                "函数 `{}` 的生成源码伴生体缺少真实私有调用边/来源/ABI",
                f.name
            ));
        }
    }
    let guards = functions
        .iter()
        .flat_map(|(_, f)| f.body.blocks.iter().flat_map(|(_, b)| b.stmts.iter()))
        .filter(|s| {
            value_of(s)
                .and_then(|v| tagged(v, "@source-companion-guard"))
                .is_some()
        })
        .count();
    if guards != variants {
        errors.push("生成源码伴生守卫数量与私有体不一致".into());
    }
}
