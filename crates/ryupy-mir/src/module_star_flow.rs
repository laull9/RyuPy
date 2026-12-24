//! 仅认证控制流叶子：真实写入后发布，真实删除检查和未绑定写入成功后撤销。
//! 旧流仍忽略初始化重置与未绑定哨兵，不借新增删除模式。
use crate::mir::*;
use rustc_hash::FxHashMap;
use std::collections::BTreeSet;

fn call(op: RuntimeFn, names: &[&str]) -> Statement {
    Statement::Eval(Rvalue::Call {
        callee: Callee::Runtime(op),
        args: names
            .iter()
            .map(|n| Operand::Const(Constant::Str((*n).to_owned())))
            .collect(),
    })
}

fn checked(stmt: &Statement, op: RuntimeFn, global: GlobalId, name: &str) -> bool {
    matches!(stmt, Statement::Eval(Rvalue::Call { callee:Callee::Runtime(actual),args }) if *actual==op
        && matches!(args.as_slice(),[Operand::Global(g),Operand::Const(Constant::Str(key))] if *g==global && key==name))
}

pub(crate) fn instrument(
    program: &mut Program,
    owner: &str,
    exports: &[ModuleExport],
    hidden: bool,
    annotation: bool,
    deleted: &BTreeSet<String>,
) -> Option<()> {
    // 不能破坏已有来源表对合成 name 与帧前言的实际顺序校验。
    let open_at = crate::source_provenance::legacy_name_publication(program, exports)?;
    let mut values = FxHashMap::default();
    let mut flags = FxHashMap::default();
    for e in exports.iter().filter(|e| !e.name.starts_with('_')) {
        match e.guard {
            ExportGuard::BoundFlag(flag) => {
                flags.insert(flag, e.name.as_str());
            }
            ExportGuard::ValueSentinel | ExportGuard::None => {
                values.insert(e.value, e.name.as_str());
            }
        }
    }
    let mut deleted_actual = BTreeSet::new();
    let deletion = !deleted.is_empty();
    let entry = program.entry;
    for (id, function) in program.functions.iter_mut() {
        let entry_block = function.body.entry;
        for (bid, block) in function.body.blocks.iter_mut() {
            let stmts = std::mem::take(&mut block.stmts);
            let mut removals = FxHashMap::default();
            if deletion {
                for (i, statement) in stmts.iter().enumerate() {
                    let Statement::SetGlobal { dest, value } = statement else {
                        continue;
                    };
                    let removed = if let Some(key) = flags.get(dest) {
                        if *value != Operand::Const(Constant::Bool(false)) {
                            continue;
                        }
                        if i > 0 && checked(&stmts[i - 1], RuntimeFn::CheckModuleDelete, *dest, key)
                        {
                            Some(*key)
                        } else if id == entry && bid == entry_block && i < open_at {
                            None
                        } else {
                            return None;
                        }
                    } else if let (Some(key), Operand::Local(temp)) = (values.get(dest), value) {
                        // 不把 MakeUnbound 产生的真实哨兵 SetGlobal 当成公开重插。
                        if i == 0
                            || !matches!(&stmts[i-1], Statement::Assign {dest, value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::MakeUnbound),args}} if dest==temp && args.is_empty())
                        {
                            continue;
                        }
                        if i < 2
                            || !checked(
                                &stmts[i - 2],
                                RuntimeFn::CheckModuleDeleteValue,
                                *dest,
                                key,
                            )
                        {
                            return None;
                        }
                        Some(*key)
                    } else {
                        None
                    };
                    if let Some(key) = removed {
                        if id != entry || !deleted.contains(key) {
                            return None;
                        }
                        deleted_actual.insert(key.to_owned());
                        removals.insert(i, key);
                    }
                }
            }
            let mut new = Vec::new();
            for (i, statement) in stmts.into_iter().enumerate() {
                if let Some(key) = removals.get(&i) {
                    new.push(statement);
                    new.push(call(RuntimeFn::RecordDeletionFlowStar, &[owner, key]));
                    continue;
                }
                let key = match &statement {
                    Statement::SetGlobal {
                        dest,
                        value: Operand::Const(Constant::Bool(true)),
                    } if flags.contains_key(dest) => flags.get(dest),
                    Statement::SetGlobal {
                        value: Operand::Const(Constant::Null),
                        ..
                    } => None,
                    Statement::SetGlobal { dest, .. } => values.get(dest),
                    _ => None,
                };
                new.push(statement);
                if let Some(key) = key {
                    new.push(call(RuntimeFn::RecordFlowStar, &[owner, key]));
                }
            }
            block.stmts = new;
        }
    }
    if deletion && &deleted_actual != deleted {
        return None;
    }
    let body = &mut program.functions[program.entry].body;
    body.blocks[body.entry].stmts.insert(
        open_at,
        call(
            if deletion {
                RuntimeFn::OpenDeletionFlowStar
            } else if annotation {
                RuntimeFn::OpenAnnotationFlowStar
            } else if hidden {
                RuntimeFn::OpenHiddenFlowStar
            } else {
                RuntimeFn::OpenFlowStar
            },
            &[owner],
        ),
    );
    Some(())
}
