//! 复核真实发射程序：只允许本模块顶层类声明持有签发依据，禁止借用其他同名模块。
//! 声明关系来自不可二写的局部 def-use，非来自源码文本。数组只能携带实际值和同一槽的原声明。
use crate::*;
use rustc_hash::{FxHashMap, FxHashSet};

#[path = "owned_type_flow.rs"]
mod flow;

// 直接 HIR 调用位置，不允许在同域方法中额外制造一个 capture。
pub(super) fn calls(
    hir: &ryupy_hir::Module,
    functions: &FxHashMap<ryupy_hir::FuncId, FnId>,
) -> Vec<(FnId, i64)> {
    use ryupy_hir::{Builtin, ClassItemKind, ExprKind};
    let mut result = Vec::new();
    for (owner, function) in hir.functions.iter() {
        if !hir.classes.iter().any(|(_, class)| {
            class.owned_type
                && (owner == hir.main
                    || class.body.iter().any(
                        |item| matches!(&item.kind,ClassItemKind::Method{func,..} if *func==owner),
                    ))
        }) {
            continue;
        }
        let exprs = &function.body.exprs;
        for (id, expr) in exprs.iter() {
            if let ExprKind::Call { callee, .. } = &expr.kind
                && let ExprKind::Attribute { base, name } = &exprs[*callee].kind
                && name.as_str() == "__call__"
                && matches!(exprs[*base].kind, ExprKind::Builtin(Builtin::Type))
            {
                result.push((functions[&owner], i64::from(id.into_raw().into_u32())));
            }
        }
    }
    result
}

pub(super) fn captured(
    hir: &ryupy_hir::Module,
    id: ryupy_hir::ClassId,
    functions: &FxHashMap<ryupy_hir::FuncId, FnId>,
) -> Vec<FnId> {
    hir.classes[id]
        .body
        .iter()
        .filter_map(|item| match &item.kind {
            ryupy_hir::ClassItemKind::Method { func, .. }
                if hir.functions[*func].closure.class_cell == Some(id) =>
            {
                Some(functions[func])
            }
            _ => None,
        })
        .collect()
}

// 只绑定未被改写的独立函数槽，不把动态模块变量或任意可调用对象视作该声明。
pub(super) fn decorator(
    hir: &ryupy_hir::Module,
    id: ryupy_hir::ClassId,
    functions: &FxHashMap<ryupy_hir::FuncId, FnId>,
    definitions: &la_arena::Arena<Function>,
) -> Option<(FnId, GlobalId)> {
    let class = &hir.classes[id];
    if !class.has_class_cell {
        return None;
    }
    let [ryupy_hir::Decorator::Expr(expr)] = class.decorators.as_slice() else {
        return None;
    };
    let ryupy_hir::ExprKind::Func(decl) = hir.functions[hir.main].body.exprs[*expr].kind else {
        return None;
    };
    let f = functions[&decl];
    Some((f, definitions[f].function_global?))
}

type Definitions<'a> = FxHashMap<LocalId, Option<(usize, &'a Rvalue)>>;

// 旧零参 super 会按查找 owner 或 TLS 而非定义位置绑定。
// 只接收直接单 cell 环境和两个显式实参。
pub(super) fn explicit_only(function: &Function) -> bool {
    function.env.is_some() && function.module_state_source.is_none()
        && function.body.blocks.iter().all(|(_,b)| b.stmts.iter().all(|stmt| {
            let (Statement::Assign{value,..} | Statement::Eval(value))=stmt else { return true; };
            match value {
                Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}
                    if matches!(args.first(),Some(Operand::Const(Constant::Str(n))) if n=="super") =>
                    matches!(args.as_slice(),[_,Operand::Array(p),Operand::Array(k),Operand::Array(v)]
                        if p.len()==2 && k.is_empty() && v.is_empty()),
                Rvalue::CallWithArgs{callee:RuntimeFn::DynBuiltin,..} | Rvalue::InstanceZeroCall{..} => false,
                _ => true,
            }
        }))
}

fn publications(
    stmts: &[&Statement],
    defs: &Definitions<'_>,
    index: usize,
    frame: LocalId,
    binding: GlobalId,
    decorated: bool,
) -> bool {
    if !matches!(defs.get(&frame),Some(Some((at,_))) if *at==index) {
        return false;
    }
    let mut finished = None;
    let mut published = None;
    for (at, statement) in stmts.iter().copied().enumerate().skip(index + 1) {
        match statement {
            Statement::Assign {
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::PrepareOwnedType),
                        ..
                    },
                ..
            }
            | Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::PrepareOwnedType),
                ..
            }) => break,
            Statement::Assign {
                dest,
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::LexicalClassFinish),
                        args,
                    },
            } if matches!(args.as_slice(),[Operand::Local(actual)] if *actual==frame) => {
                if finished.is_some()
                    || !matches!(defs.get(dest),Some(Some((where_,_))) if *where_==at)
                {
                    return false;
                }
                finished = Some((*dest, at));
            }
            Statement::SetGlobal { dest, value } if *dest == binding && published.is_none() => {
                let (Some((original, finish)), Operand::Local(result)) = (finished, value) else {
                    return false;
                };
                if !decorated {
                    if original != *result {
                        return false;
                    }
                } else {
                    let Some(Some((
                        call,
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::CallValue),
                            args,
                        },
                    ))) = defs.get(result)
                    else {
                        return false;
                    };
                    if !(finish < *call
                        && *call < at
                        && matches!(args.as_slice(),[Operand::Local(target),Operand::Array(pos),Operand::Array(keys),Operand::Array(vals)]
                            if matches!(defs.get(target),Some(Some((freeze,Rvalue::Use(_)))) if *freeze<index) && keys.is_empty() && vals.is_empty() && matches!(pos.as_slice(), [Operand::Local(value)] if *value==original)))
                    {
                        return false;
                    }
                }
                published = Some(at);
            }
            _ => {}
        }
    }
    published.is_some()
}

fn edge(
    defs: &Definitions<'_>,
    stmts: &[&Statement],
    site: usize,
    actual: LocalId,
    expected: LocalId,
    issuer: i64,
    binding: GlobalId,
) -> bool {
    let def = |local: &LocalId| defs.get(local).copied().flatten();
    let Some((
        read,
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::LoadName),
            args,
        },
    )) = def(&actual)
    else {
        return false;
    };
    let [Operand::Global(slot), Operand::Const(Constant::Str(name))] = args.as_slice() else {
        return false;
    };
    let Some((
        finish,
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::LexicalClassFinish),
            args,
        },
    )) = def(&expected)
    else {
        return false;
    };
    let [Operand::Local(frame)] = args.as_slice() else {
        return false;
    };
    let Some((
        prepare,
        Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::PrepareOwnedType),
            args,
        },
    )) = def(frame)
    else {
        return false;
    };
    let [
        Operand::Const(Constant::Str(key)),
        Operand::Array(bases),
        Operand::Array(explicit),
        Operand::Const(Constant::I64(site_id)),
    ] = args.as_slice()
    else {
        return false;
    };
    let [Operand::Local(base)] = bases.as_slice() else {
        return false;
    };
    if *site_id != issuer
        || *slot != binding
        || !explicit.is_empty()
        || key != name
        || !(prepare < finish && finish < read && read + 1 == site)
    {
        return false;
    }
    let Some((mut root_at, root)) = def(base) else {
        return false;
    };
    let root = if let Rvalue::Use(Operand::Local(referenced)) = root {
        let Some((origin_at, value)) = def(referenced) else {
            return false;
        };
        if origin_at >= root_at {
            return false;
        }
        root_at = origin_at;
        value
    } else {
        root
    };
    root_at<prepare && matches!(root,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::TypeObject),args}
        if matches!(args.as_slice(),[Operand::Const(Constant::Str(label))] if label=="type"))
        && stmts[finish+1..read].iter().any(|s|
        matches!(s,Statement::SetGlobal{dest,value:Operand::Local(issuer)} if dest==slot && *issuer==expected))
}

// 只在源码真实 Legacy entry 上消费。每个元类站点按原 HIR 直接声明顺序核对一次。
// 不能把同名外模块槽、旧代码签名或相邻的另一个有效元类当作当前站点的授权。
// A retried static module must clear its own public dynamic slots before the
// first frame push. Use the real entry and source marker, never dump/arena order.
fn prelude(function: &Function) -> Option<&[Statement]> {
    let (_, entry) = function
        .body
        .blocks
        .iter()
        .find(|(id, _)| *id == function.body.entry)?;
    let marker = entry.stmts.iter().position(|stmt| {
        matches!(
            stmt,
            Statement::Assign {
                value: Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),
                    ..
                },
                ..
            }
        )
    })?;
    Some(&entry.stmts[..marker])
}

fn resets(function: &Function, sites: &[crate::module_execution::OwnedSite]) -> bool {
    if sites.is_empty() {
        return true;
    }
    let Some(prefix) = prelude(function) else {
        return false;
    };
    // build.rs allocates ModuleVar globals and writes Null in the very same
    // hir.vars order. link.rs remaps globals in allocation order. Class order
    // need not agree: an earlier assignment can have reserved a later slot.
    let mut expected: Vec<_> = sites.iter().map(|site| site.binding).collect();
    expected.sort_by_key(|id| id.into_raw().into_u32());
    let slots: FxHashSet<_> = expected.iter().copied().collect();
    let mut writes = prefix.iter().filter_map(|stmt| match stmt {
        Statement::SetGlobal { dest, value } if slots.contains(dest) => Some((*dest, value)),
        _ => None,
    });
    expected.into_iter().all(|slot| {
        matches!(writes.next(),
        Some((dest,Operand::Const(Constant::Null))) if dest==slot)
    }) && writes.next().is_none()
}

pub(super) fn verify(
    function: &Function,
    source: Option<&LegacySourceEntry>,
    allowed: &[i64],
    errors: &mut Vec<String>,
) {
    let declared = source.map(|e| e.owned_sites.as_slice()).unwrap_or_default();
    if !resets(function, declared) {
        errors.push("元类公开槽重置缺失、重复、错序或不是未绑定哨兵".into());
    }
    let Some(sequence) = flow::check(function, declared, allowed) else {
        errors.push("元类签发需入口唯一正常路径、原异常清理与真实调用点".into());
        return;
    };
    let mut sites = declared.iter();
    let mut defs = Definitions::default();
    for (index, statement) in sequence.iter().copied().enumerate() {
        if let Statement::Assign { dest, value } = statement {
            defs.entry(*dest)
                .and_modify(|entry| *entry = None)
                .or_insert(Some((index, value)));
        }
    }
    let mut previous = None;
    let mut identities = FxHashMap::default();
    for (index, stmt) in sequence.iter().copied().enumerate() {
        let (Statement::Assign { value, .. } | Statement::Eval(value)) = stmt else {
            continue;
        };
        let Rvalue::Call {
            callee: Callee::Runtime(op),
            args,
        } = value
        else {
            continue;
        };
        if *op != RuntimeFn::PrepareOwnedType {
            continue;
        }
        let Some(decl) = sites.next() else {
            errors.push("多余或未签发的元类声明".into());
            continue;
        };
        let valid = match args.as_slice() {
            [
                Operand::Const(Constant::Str(name)),
                Operand::Array(_),
                Operand::Array(pair),
                Operand::Const(Constant::I64(id)),
            ] if name == &decl.name
                && *id == decl.site
                && previous.is_none_or(|old| old < *id)
                && !identities.contains_key(&decl.binding) =>
            {
                if !matches!(stmt,Statement::Assign {dest,..} if publications(&sequence,&defs,index,*dest,decl.binding,decl.decorated))
                {
                    errors.push("类体没有从唯一原声明完成晚发布".into());
                }
                previous = Some(*id);
                identities.insert(decl.binding, *id);
                let pair = if decl.captured.is_empty() {
                    pair.as_slice()
                } else {
                    let Some((_, rest)) = pair.split_last() else {
                        errors.push("缺失词法 cell 私有后缀".into());
                        continue;
                    };
                    rest
                };
                match (pair, decl.metaclass) {
                    ([], None) => true,
                    ([Operand::Local(actual), Operand::Local(expected)], Some((issuer, slot)))
                        if issuer < *id && identities.get(&slot) == Some(&issuer) =>
                    {
                        let Some(at) = index.checked_sub(usize::from(!decl.captured.is_empty()))
                        else {
                            errors.push("词法 cell 的签发使用点越过入口边界".into());
                            continue;
                        };
                        edge(&defs, &sequence, at, *actual, *expected, issuer, slot)
                    }
                    _ => false,
                }
            }
            _ => false,
        };
        if !valid {
            errors.push("元类 site 与本模块直接声明/公开槽不一致".into());
        }
    }
    if sites.next().is_some() {
        errors.push("缺失元类声明".into());
    }
}

pub(super) fn exports(
    program: &LinkedProgram,
    module: &ModuleDef,
    source: &LegacySourceEntry,
) -> bool {
    if source.owned_sites.is_empty() {
        return true;
    }
    // An extra foreign reset must fail even if all legitimate resets remain.
    let slots: FxHashSet<_> = source.owned_sites.iter().map(|s| s.binding).collect();
    if program.modules.iter().any(|(_, other)| {
        other.init != module.init
            && program
                .functions
                .iter()
                .find(|(id, _)| *id == other.init)
                .and_then(|(_, f)| prelude(f))
                .is_some_and(|prefix| {
                    prefix.iter().any(
                        |stmt| matches!(stmt,Statement::SetGlobal{dest,..} if slots.contains(dest)),
                    )
                })
    }) {
        return false;
    }
    source.owned_sites.iter().all(|s| {
        let mut matches = module
            .exports
            .iter()
            .filter(|e| e.name == s.name || e.value == s.binding);
        matches.next().is_some_and(|e| {
            e.name == s.name
                && e.value == s.binding
                && matches!(e.guard, ExportGuard::ValueSentinel)
        }) && matches.next().is_none()
            && program.globals.iter().any(|(g, d)| {
                g == s.binding
                    && d.ty == MirType::Dynamic
                    && d.storage == GlobalStorage::LegacyStatic
            })
            && !program.modules.iter().any(|(_, foreign)| {
                foreign.init != module.init && foreign.exports.iter().any(|e| e.value == s.binding)
            })
    })
}
