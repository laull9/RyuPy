//! 第一阶段仅认证从真实入口到最后一次类发布的单前驱直线。
//! arena 编号仅用于 CIL 异常区间；声明顺序完全按实际 Goto 路径决定。
use crate::module_execution::OwnedSite;
use crate::*;
use rustc_hash::{FxHashMap, FxHashSet};

#[derive(Default)]
struct Incoming {
    normal: usize,
    handlers: usize,
    protected: Vec<usize>,
}

struct Graph<'a> {
    blocks: FxHashMap<BlockId, &'a BasicBlock>,
    incoming: FxHashMap<BlockId, Incoming>,
    live: FxHashSet<BlockId>,
    definitions: FxHashMap<LocalId, usize>,
}

fn ordinal(id: BlockId) -> usize {
    id.into_raw().into_u32() as usize
}

fn targets(term: &Terminator) -> Vec<BlockId> {
    match term {
        Terminator::Goto(to) => vec![*to],
        Terminator::Branch { then_, else_, .. } => vec![*then_, *else_],
        Terminator::Suspend { resume, .. } => vec![*resume],
        Terminator::Return(_) | Terminator::Raise { .. } | Terminator::Unreachable => vec![],
    }
}

impl<'a> Graph<'a> {
    fn new(body: &'a Body) -> Option<Self> {
        let blocks: FxHashMap<_, _> = body.blocks.iter().collect();
        let mut incoming: FxHashMap<_, _> =
            blocks.keys().map(|id| (*id, Incoming::default())).collect();
        let mut definitions = FxHashMap::default();
        // 全函数计数，包括不可达尾块。任何第二普通前驱或外层异常入口都不能借道前缀。
        for block in blocks.values() {
            for to in targets(&block.terminator) {
                incoming.get_mut(&to)?.normal += 1;
            }
            for stmt in &block.stmts {
                if let Statement::Assign { dest, .. } = stmt {
                    *definitions.entry(*dest).or_insert(0usize) += 1;
                }
            }
            if let Terminator::Suspend {
                input: Some(dest), ..
            } = &block.terminator
            {
                *definitions.entry(*dest).or_insert(0usize) += 1;
            }
        }
        for (i, region) in body.regions.iter().enumerate() {
            incoming.get_mut(&region.handler)?.handlers += 1;
            let start = ordinal(region.try_start);
            let end = start.checked_add(region.try_len)?;
            if start == end || end > blocks.len() {
                return None;
            }
            for (id, edges) in &mut incoming {
                if (start..end).contains(&ordinal(*id)) {
                    edges.protected.push(i);
                }
            }
        }
        let mut live = FxHashSet::default();
        let mut queue = vec![body.entry];
        while let Some(id) = queue.pop() {
            if live.insert(id) {
                queue.extend(targets(&blocks.get(&id)?.terminator));
                for region in &incoming.get(&id)?.protected {
                    queue.push(body.regions[*region].handler);
                }
            }
        }
        Some(Self {
            blocks,
            incoming,
            live,
            definitions,
        })
    }

    fn next(&self, id: BlockId) -> Option<BlockId> {
        let Terminator::Goto(to) = self.blocks[&id].terminator else {
            return None;
        };
        let edges = self.incoming.get(&to)?;
        (edges.normal == 1 && edges.handlers == 0).then_some(to)
    }

    // 对齐 class_cleanup.rs 的真实 CatchAll。只准原异常原样 Raise；不能进入另一个处理器。
    fn cleanup(&self, body: &Body, id: BlockId, frame: LocalId) -> Option<()> {
        let [index] = self.incoming[&id].protected.as_slice() else {
            return None;
        };
        let region = &body.regions[*index];
        if region.try_start != id
            || region.try_len != 1
            || region.kind != RegionKind::CatchAll
            || region.source_handler_chain.is_some()
        {
            return None;
        }
        let eh = &self.incoming[&region.handler];
        if eh.normal != 0 || eh.handlers != 1 || !eh.protected.is_empty() {
            return None;
        }
        let handler = self.blocks[&region.handler];
        let [
            Statement::Assign {
                dest,
                value: Rvalue::CatchException,
            },
            Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::ClassDefinitionAbort),
                args,
            }),
        ] = handler.stmts.as_slice()
        else {
            return None;
        };
        if Some(*dest) != region.exc_local
            || self.definitions.get(dest) != Some(&1)
            || !matches!(args.as_slice(), [Operand::Local(actual)] if *actual == frame)
            || !matches!(&handler.terminator, Terminator::Raise {
                value: Some(Operand::Local(error)), cause: None
            } if error == dest)
        {
            return None;
        }
        Some(())
    }

    fn corridor(&self, body: &'a Body, sites: &[OwnedSite]) -> Option<Vec<&'a Statement>> {
        let mut path = Vec::new();
        let mut cursor = body.entry;
        let mut offset = 0;
        let mut seen = FxHashSet::default();
        let entry = &self.incoming[&cursor];
        if entry.normal != 0 || entry.handlers != 0 {
            return None;
        }
        for site in sites {
            let frame = loop {
                if !seen.insert(cursor) || !self.incoming[&cursor].protected.is_empty() {
                    return None;
                }
                let rest = self.blocks[&cursor].stmts.get(offset..)?;
                path.extend(rest.iter());
                offset = 0;
                cursor = self.next(cursor)?;
                if let Some(Statement::Assign {
                    dest,
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::PrepareOwnedType),
                            ..
                        },
                }) = rest.last()
                {
                    break *dest;
                }
            };
            if !seen.insert(cursor) {
                return None;
            }
            self.cleanup(body, cursor, frame)?;
            let protected = &self.blocks[&cursor].stmts;
            if !matches!(protected.last(), Some(Statement::Assign { value: Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::LexicalClassFinish), args
            }, .. }) if matches!(args.as_slice(), [Operand::Local(actual)] if *actual == frame))
            {
                return None;
            }
            path.extend(protected.iter());
            cursor = self.next(cursor)?;
            if seen.contains(&cursor) || !self.incoming[&cursor].protected.is_empty() {
                return None;
            }
            // apply_decorators emits exactly one CallValue for the sole permitted expression.
            let publish = self.blocks[&cursor]
                .stmts
                .get(..if site.decorated { 2 } else { 1 })?;
            if !matches!(publish.last(), Some(Statement::SetGlobal { dest, .. }) if *dest == site.binding)
            {
                return None;
            }
            if site.decorated
                && !matches!(
                    publish.first(),
                    Some(Statement::Assign {
                        value: Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::CallValue),
                            ..
                        },
                        ..
                    })
                )
            {
                return None;
            }
            offset = publish.len();
            path.extend(publish.iter());
        }
        Some(path)
    }
}

fn operation(stmt: &Statement) -> Option<(RuntimeFn, &[Operand])> {
    let (Statement::Assign { value, .. } | Statement::Eval(value)) = stmt else {
        return None;
    };
    match value {
        Rvalue::Call {
            callee: Callee::Runtime(op),
            args,
        } => Some((*op, args)),
        _ => None,
    }
}

// HIR 记录的是直接调用表达式，而非“凡是本单元方法即可”。调用可能在分支内，
// 因此不用全局前缀要求；直接 TypeObject 必须在同块紧邻在前且全函数唯一。
pub(super) fn check<'a>(
    function: &'a Function,
    sites: &[OwnedSite],
    allowed: &[i64],
) -> Option<Vec<&'a Statement>> {
    let body = &function.body;
    let mut calls = Vec::new();
    let mut prepares = 0;
    for (id, block) in body.blocks.iter() {
        for (pos, stmt) in block.stmts.iter().enumerate() {
            match operation(stmt) {
                Some((RuntimeFn::PrepareOwnedType, _)) => prepares += 1,
                Some((RuntimeFn::CaptureOwnedTypeCall, args)) => {
                    let [Operand::Local(root), Operand::Const(Constant::I64(site))] = args else {
                        return None;
                    };
                    if !matches!(stmt, Statement::Assign { .. }) {
                        return None;
                    }
                    calls.push((id, pos, *root, *site));
                }
                _ => {}
            }
        }
    }
    if prepares != sites.len() || calls.len() != allowed.len() {
        return None;
    }
    if prepares == 0 && calls.is_empty() {
        return Some(Vec::new());
    }
    let mut graph = Graph::new(body)?;
    // CIL arguments and the dynamic function/closure owner already have incoming
    // values. A forged Assign to one of those slots is not a private single-def.
    for slot in function
        .params
        .iter()
        .copied()
        .chain(function.env)
        .chain(function.module_state)
        .chain(function.dynamic_origin.map(|origin| origin.owner))
    {
        *graph.definitions.entry(slot).or_default() += 1;
    }
    let mut expected: FxHashSet<_> = allowed.iter().copied().collect();
    for (id, pos, root, site) in calls {
        if !graph.live.contains(&id)
            || !expected.remove(&site)
            || graph.definitions.get(&root) != Some(&1)
        {
            return None;
        }
        let previous = graph.blocks[&id].stmts.get(pos.checked_sub(1)?)?;
        if !matches!(previous, Statement::Assign { dest, value: Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::TypeObject), args
        }} if *dest == root && matches!(args.as_slice(), [Operand::Const(Constant::Str(s))] if s == "type"))
        {
            return None;
        }
    }
    if !expected.is_empty() {
        return None;
    }
    if sites.is_empty() {
        return Some(Vec::new());
    }
    let path = graph.corridor(body, sites)?;
    // 后继或不可达块也不得重定义前缀的私有 local。
    if path.iter().any(|stmt| {
        matches!(stmt, Statement::Assign { dest, .. }
        if graph.definitions.get(dest) != Some(&1))
    }) {
        return None;
    }
    Some(path)
}
