//! 真实可变直调核验：公有读取、私有身份守卫、两个实际分支和同一个冻结对象。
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

// 守卫定义须控制实际分支；每个EH处理入口独立视作根，不能从异常旁路取得权威。
fn dominates(body: &Body, def: BlockId, site: BlockId) -> bool {
    if def == site {
        return true;
    }
    let mut visited = FxHashSet::default();
    let mut pending = vec![body.entry];
    pending.extend(body.regions.iter().map(|r| r.handler));
    while let Some(block) = pending.pop() {
        if block == def || !visited.insert(block) {
            continue;
        }
        if block == site {
            return false;
        }
        pending.extend(successors(&body.blocks[block].terminator));
    }
    true
}

pub(crate) fn contains_guarded(
    caller: &Function,
    target: FnId,
    definition: &Function,
    public: GlobalId,
) -> bool {
    let Some(private) = definition.dynamic_origin.and_then(|o| o.source_global) else {
        return false;
    };
    if private == public
        || definition.ret != MirType::Dynamic
        || definition.function_global != Some(public)
    {
        return false;
    }
    let body = &caller.body;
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
    // 每个冻结临时局部必须唯一赋值，不能从公开变量/另一guard获得权限。
    let single = |local: &LocalId| {
        writes.get(local).and_then(|v| {
            if v.len() == 1 {
                v.first().copied()
            } else {
                None
            }
        })
    };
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
                callee: Callee::Runtime(RuntimeFn::IsSame),
                args,
            },
        )) = single(guard)
        else {
            continue;
        };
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
        if args.first() != Some(&Operand::Global(public))
            || read_block != guard_block
            || read_index >= guard_index
            || !dominates(body, guard_block, site)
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
        let bound = fast.stmts.iter().find_map(|stmt| match stmt {
            Statement::Assign {
                dest,
                value:
                    Rvalue::Call {
                        callee: Callee::Fn(id),
                        args,
                    },
            } if *id == target && args.last() == Some(&owner) => Some(*dest),
            _ => None,
        });
        let Some(result) = bound else {
            continue;
        };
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
            return true;
        }
    }
    false
}
