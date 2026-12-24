//! 实际公开可变直调：按目标ID索引全图实际边、证明每条直达支配与真实冻结对象。
use crate::mir::*;
use rustc_hash::{FxHashMap, FxHashSet};

fn successors(t: &Terminator) -> Vec<BlockId> {
    match t {
        Terminator::Goto(id) => vec![*id],
        Terminator::Branch { then_, else_, .. } => vec![*then_, *else_],
        Terminator::Suspend { resume, .. } => vec![*resume],
        _ => Vec::new(),
    }
}

fn called(stmt: &Statement) -> Option<FnId> {
    match stmt {
        Statement::Assign {
            value:
                Rvalue::Call {
                    callee: Callee::Fn(id),
                    ..
                },
            ..
        }
        | Statement::Eval(Rvalue::Call {
            callee: Callee::Fn(id),
            ..
        }) => Some(*id),
        _ => None,
    }
}

// 一次遍历实际指令建立真实目标->调用者索引；仅选中可变实验时使用。
pub(crate) fn dependencies(
    functions: &la_arena::Arena<Function>,
    targets: &FxHashSet<FnId>,
) -> FxHashMap<FnId, FxHashSet<FnId>> {
    let mut result = FxHashMap::default();
    if targets.is_empty() {
        return result;
    }
    for (id, f) in functions.iter() {
        for (_, block) in f.body.blocks.iter() {
            for target in block
                .stmts
                .iter()
                .filter_map(called)
                .filter(|t| targets.contains(t))
            {
                result
                    .entry(target)
                    .or_insert_with(FxHashSet::default)
                    .insert(id);
            }
        }
    }
    result
}

fn reached(body: &Body, excluded: Option<BlockId>) -> FxHashSet<BlockId> {
    let mut visited = FxHashSet::default();
    let mut pending = vec![body.entry];
    // 每个EH处理入口作为独立根，不能从异常旁路取得权限。
    pending.extend(body.regions.iter().map(|r| r.handler));
    while let Some(block) = pending.pop() {
        if Some(block) == excluded
            || block.into_raw().into_u32() as usize >= body.blocks.len()
            || !visited.insert(block)
        {
            continue;
        }
        pending.extend(successors(&body.blocks[block].terminator));
    }
    visited
}

fn dominates(body: &Body, def: BlockId, site: BlockId, reachable: &FxHashSet<BlockId>) -> bool {
    reachable.contains(&def)
        && reachable.contains(&site)
        && (def == site || !reached(body, Some(def)).contains(&site))
}

/// 若存在未验证的直调（包括一个合法guard之外的额外裸调用）则拒绝。None表示非法，
/// Some(false)仅有已存在的缺省保护或没有直达，Some(true)亦有实际本层公共身份guard。
pub(crate) fn coverage(
    caller: &Function,
    target: FnId,
    definition: &Function,
    public: GlobalId,
) -> Option<bool> {
    let mut direct = FxHashSet::default();
    for (id, block) in caller.body.blocks.iter() {
        for (i, stmt) in block.stmts.iter().enumerate() {
            if called(stmt) == Some(target) {
                direct.insert((id, i));
            }
        }
    }
    if direct.is_empty() {
        return Some(false);
    }
    let private = definition.dynamic_origin.and_then(|o| o.source_global)?;
    if private == public
        || definition.ret != MirType::Dynamic
        || definition.function_global != Some(public)
    {
        return None;
    }
    let body = &caller.body;
    let reachable = reached(body, None);
    let mut writes = FxHashMap::default();
    let mut incoming = FxHashMap::default();
    for (id, block) in body.blocks.iter() {
        for successor in successors(&block.terminator) {
            incoming.entry(successor).or_insert_with(Vec::new).push(id);
        }
        for (i, stmt) in block.stmts.iter().enumerate() {
            if let Statement::Assign { dest, value } = stmt {
                writes
                    .entry(*dest)
                    .or_insert_with(Vec::new)
                    .push((id, i, value));
            }
        }
    }
    // 冻结对象和guard必须是实际唯一赋值的编译临时局部，不得由形参或用户可写槽冒充。
    let single = |local: &LocalId| {
        if caller.params.contains(local)
            || local.into_raw().into_u32() as usize >= body.locals.len()
            || body.locals[*local].name.is_some()
        {
            return None;
        }
        writes.get(local).and_then(|v| {
            if v.len() == 1 {
                v.first().copied()
            } else {
                None
            }
        })
    };
    let mut covered = FxHashSet::default();
    let mut public_guard = false;
    for (site, block) in body.blocks.iter() {
        let Terminator::Branch {
            cond: Operand::Local(guard),
            then_,
            else_,
        } = &block.terminator
        else {
            continue;
        };
        let Some((
            guard_block,
            guard_index,
            Rvalue::Call {
                callee: Callee::Runtime(kind),
                args,
            },
        )) = single(guard)
        else {
            continue;
        };
        // 旧缺省调用的实际FunctionDefaultsUnobserved在参数之后验证同一冻结对象；
        // 本层IsSame在实参之前紧接LoadName，无其它运行时操作。
        let is_public = *kind == RuntimeFn::IsSame;
        if !is_public && *kind != RuntimeFn::FunctionDefaultsUnobserved {
            continue;
        }
        let [Operand::Local(callable), Operand::Global(anchor)] = args.as_slice() else {
            continue;
        };
        if *anchor != private {
            continue;
        }
        let Some((
            read_block,
            read_index,
            Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::LoadName),
                args,
            },
        )) = single(callable)
        else {
            continue;
        };
        let read_matches = matches!(args.as_slice(),[Operand::Global(g),Operand::Const(Constant::Str(name))] if *g==public&&*name==definition.name);
        let read_before = if is_public {
            read_block == guard_block && read_index + 1 == guard_index
        } else {
            dominates(body, read_block, guard_block, &reachable)
                && (read_block != guard_block || read_index < guard_index)
        };
        if !read_matches
            || !read_before
            || !dominates(body, guard_block, site, &reachable)
            || !reachable.contains(then_)
            || !reachable.contains(else_)
            || then_ == else_
            || body.entry == *then_
            || body.entry == *else_
            || incoming.get(then_).is_none_or(|v| v.as_slice() != [site])
            || incoming.get(else_).is_none_or(|v| v.as_slice() != [site])
            || body
                .regions
                .iter()
                .any(|r| r.handler == *then_ || r.handler == *else_)
        {
            continue;
        }
        let fast = &body.blocks[*then_];
        let slow = &body.blocks[*else_];
        let owner = Operand::Local(*callable);
        let mut bounds = fast
            .stmts
            .iter()
            .enumerate()
            .filter_map(|(i, stmt)| match stmt {
                Statement::Assign {
                    dest,
                    value:
                        Rvalue::Call {
                            callee: Callee::Fn(id),
                            args,
                        },
                } if *id == target && args.last() == Some(&owner) => Some((i, *dest)),
                _ => None,
            });
        let Some((index, result)) = bounds.next() else {
            continue;
        };
        if bounds.next().is_some() {
            continue;
        }
        let fallback = slow.stmts.iter().any(|stmt| match stmt {
            Statement::Assign {
                dest,
                value: Rvalue::DynCallValue { callee, .. },
            } => *dest == result && *callee == owner,
            Statement::Assign {
                dest,
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::CallValue),
                        args,
                    },
            } => *dest == result && args.first() == Some(&owner),
            _ => false,
        });
        if fallback
            && matches!((&fast.terminator,&slow.terminator),(Terminator::Goto(a),Terminator::Goto(b)) if a==b)
        {
            covered.insert((*then_, index));
            public_guard |= is_public;
        }
    }
    (covered == direct).then_some(public_guard)
}
