//! 验证receipt唯一归属、定义签发顺序、每个公开写的撤销和唯一真实编译捕获；link后再检查。
use super::*;

fn has_receipt(o: &Operand, fields: &FxHashSet<GlobalId>) -> bool {
    match o {
        Operand::Global(g) => fields.contains(g),
        Operand::Array(values) => values.iter().any(|v| has_receipt(v, fields)),
        _ => false,
    }
}
fn reads_receipt(s: &Statement, fields: &FxHashSet<GlobalId>) -> bool {
    if let Some(value) = value_of(s) {
        return crate::source_provenance::operands(value)
            .iter()
            .any(|o| has_receipt(o, fields));
    }
    match s {
        Statement::SetGlobal { value, .. } => has_receipt(value, fields),
        Statement::SetField { obj, value, .. } => {
            has_receipt(obj, fields) || has_receipt(value, fields)
        }
        _ => false,
    }
}
fn terminator_reads(t: &Terminator, fields: &FxHashSet<GlobalId>) -> bool {
    match t {
        Terminator::Branch { cond, .. } | Terminator::Suspend { value: cond, .. } => {
            has_receipt(cond, fields)
        }
        Terminator::Return(v) => v.as_ref().is_some_and(|o| has_receipt(o, fields)),
        Terminator::Raise { value, cause } => {
            value.iter().chain(cause).any(|o| has_receipt(o, fields))
        }
        _ => false,
    }
}

pub(crate) fn validate(
    functions: &Arena<Function>,
    globals: &Arena<GlobalDecl>,
    errors: &mut Vec<String>,
) {
    let uses = match captures(functions, globals, true) {
        Ok(uses) => uses,
        Err(error) => {
            errors.push(error);
            return;
        }
    };
    let reserved: FxHashSet<_> = functions
        .iter()
        .flat_map(|(_, f)| {
            [
                f.function_global,
                f.signature_global,
                f.defaults_global,
                f.specialization_identity_global,
                f.dynamic_origin.and_then(|o| o.source_global),
            ]
        })
        .flatten()
        .collect();
    let mut receipts = FxHashMap::default();
    let mut publics = FxHashMap::default();
    let mut roots: FxHashMap<FnId, usize> = FxHashMap::default();
    for (id, f) in functions.iter() {
        let Some(field) = f.dynamic_origin.and_then(|o| o.source_proof_global) else {
            continue;
        };
        let Some(bind) = binding(functions, globals, id) else {
            errors.push("生成源码receipt缺少实际Legacy定义来源".into());
            continue;
        };
        if reserved.contains(&field)
            || receipts.insert(field, bind).is_some()
            || publics.insert(bind.public, bind).is_some()
            || !globals.iter().any(|(g, d)| {
                g == field && d.ty == MirType::Dynamic && d.storage == GlobalStorage::LegacyStatic
            })
        {
            errors.push("生成源码receipt不得共享普通来源、公开/签名或其它定义".into());
        }
        *roots.entry(bind.entry).or_default() += 1;
    }
    let fields: FxHashSet<_> = receipts.keys().copied().collect();
    let used: FxHashSet<_> = uses.iter().map(|c| c.field).collect();
    if fields != used {
        errors.push("生成源码receipt必须对应实际已封存站".into());
    }
    if fields.is_empty() {
        return;
    }
    let reads: FxHashSet<_> = uses
        .iter()
        .map(|c| (c.caller, c.block, c.index, c.field))
        .collect();
    let snapshots: FxHashMap<_, _> = uses.iter().map(|c| ((c.caller, c.local), *c)).collect();
    if snapshots.len() != uses.len() {
        errors.push("生成源码receipt快照不得跨实际站复用".into());
    }
    let consumers: FxHashSet<_> = uses
        .iter()
        .map(|c| (c.caller, c.local, c.consumer))
        .collect();
    let mut resets: FxHashMap<GlobalId, usize> = FxHashMap::default();
    let mut definitions: FxHashMap<GlobalId, usize> = FxHashMap::default();
    for (id, f) in functions.iter() {
        for (bid, b) in f.body.blocks.iter() {
            for (i, s) in b.stmts.iter().enumerate() {
                if reads_receipt(s, &fields)
                    && !matches!(s,Statement::Assign{value:Rvalue::Use(Operand::Global(g)),..} if reads.contains(&(id,bid,i,*g)))
                {
                    errors.push("生成源码receipt不得作为普通值读取、传输或发布".into());
                }
                for local in crate::local_access::statement_reads(s) {
                    if let Some(c) = snapshots.get(&(id, local))
                        && !consumers.contains(&(id, local, (bid, i)))
                        && !is_forwarded_receipt(functions, id, s, *c)
                    {
                        errors.push(
                            "生成源码receipt快照只允许进入真实站/已验证私有伴生，不得逃逸".into(),
                        );
                    }
                }
                let Statement::SetGlobal { dest, value } = s else {
                    continue;
                };
                if let Some(&bind) = publics.get(dest) {
                    let prev = i.checked_sub(1).and_then(|p| b.stmts.get(p));
                    if b.stmts.get(i + 1) != Some(&mirror(prev, bind, value)) {
                        errors.push("生成源码receipt未与实际公开写的成功路径同步撤销/签发".into());
                    }
                }
                let Some(&bind) = receipts.get(dest) else {
                    continue;
                };
                if id == bind.entry && bid == f.body.entry && i < roots[&id] && *s == clear(bind) {
                    *resets.entry(*dest).or_default() += 1;
                    continue;
                }
                let previous = i.checked_sub(1).and_then(|p| b.stmts.get(p));
                let prior = i.checked_sub(2).and_then(|p| b.stmts.get(p));
                if let Some(Statement::SetGlobal {
                    dest: public,
                    value: v,
                }) = previous
                    && *public == bind.public
                    && *s == mirror(prior, bind, v)
                {
                    if publication(prior, bind, v) {
                        if id != bind.entry
                            || !matches!(def(f,v,bid,i),Some((_,producer,_,Rvalue::MakeFunction{func,..})) if producer==bid&&*func==bind.owner)
                        {
                            errors.push(
                                "生成源码receipt只能由实际module定义的新函数对象重新签发".into(),
                            );
                        }
                        *definitions.entry(*dest).or_default() += 1;
                    }
                } else {
                    errors.push("生成源码receipt存在未认证写".into());
                }
            }
            if crate::local_access::terminator_reads(&b.terminator)
                .iter()
                .any(|local| snapshots.contains_key(&(id, *local)))
            {
                errors.push("生成源码receipt快照不得逃逸到终结器".into());
            }
            if terminator_reads(&b.terminator, &fields) {
                errors.push("生成源码receipt不能逃逸为返回值或分支值".into());
            }
        }
    }
    for field in fields {
        if resets.get(&field) != Some(&1) || definitions.get(&field) != Some(&1) {
            errors.push("生成源码receipt必须在真实入口清除并由唯一真实定义发布".into());
        }
    }
}

#[cfg(feature = "native-source-companion")]
fn is_forwarded_receipt(
    functions: &Arena<Function>,
    caller: FnId,
    s: &Statement,
    c: Capture,
) -> bool {
    if !c.forwarded {
        return false;
    }
    if let Some(Rvalue::Call {
        callee: Callee::Fn(target),
        args,
    }) = value_of(s)
        && let Some((_, f)) = functions.iter().find(|(id, _)| id == target)
        && let FunctionCore::SourceProofCompanion {
            caller: expected,
            generator,
            ..
        } = f.core
    {
        return expected == caller
            && generator == c.function
            && args.get(f.param_meta.len() + 1) == Some(&Operand::Local(c.local));
    }
    false
}
#[cfg(not(feature = "native-source-companion"))]
fn is_forwarded_receipt(_: &Arena<Function>, _: FnId, _: &Statement, c: Capture) -> bool {
    debug_assert!(!c.forwarded);
    false
}
