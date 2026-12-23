//! 稳定 from 导入与已发射的模板原根做链接。未出现过模板构造的普通类图不重写。
//! 只替换紧邻目标的单基验证与冷构造；接收模块和根导出仍须由运行时凭执行身份复核。
use crate::modules::{SourceKind, SourceModule};
use ryupy_mir::{
    Callee, Constant, ModuleExecutionKind, Operand, Program, RuntimeFn, Rvalue, Statement, UnitMeta,
};
use std::collections::{BTreeMap, BTreeSet};

pub(super) fn select(
    sources: &[SourceModule],
    units: &mut [(Program, UnitMeta)],
) -> anyhow::Result<()> {
    let allowed: BTreeMap<_, _> = sources
        .iter()
        .filter(|s| {
            s.hard && !s.candidate && s.catalog.is_none() && s.kind == SourceKind::ModuleFile
        })
        .map(|s| (s.name.as_str(), s))
        .collect();
    let mut roots = BTreeSet::new();
    for (program, unit) in units.iter() {
        if unit.execution != ModuleExecutionKind::LegacySingleton
            || !allowed.contains_key(unit.name.as_str())
        {
            continue;
        }
        for (_, block) in program.functions[program.entry].body.blocks.iter() {
            for stmt in &block.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                            args,
                        },
                    ..
                } = stmt
                    && let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(empty),
                        Operand::Const(Constant::Str(plan)),
                    ] = args.as_slice()
                    && empty.is_empty()
                    && plan == "@template:"
                {
                    roots.insert((unit.name.clone(), name.clone()));
                }
            }
        }
    }
    if roots.is_empty() {
        return Ok(());
    }
    for (program, unit) in units.iter_mut() {
        let Some(source) = allowed.get(unit.name.as_str()) else {
            continue;
        };
        if unit.execution != ModuleExecutionKind::LegacySingleton {
            continue;
        }
        let mut targets = BTreeMap::new();
        for (child, parents) in
            ryupy_hir::linked_ordinary_candidates(&source.package, &source.parsed.module.body)
        {
            if let [root] = parents.as_slice()
                && root.0 != unit.name
                && roots.contains(root)
            {
                targets.insert(
                    child,
                    format!("@import-template:{}#{}#{}", unit.name, root.0, root.1),
                );
            }
        }
        if targets.is_empty() {
            continue;
        }
        for (_, block) in program.functions[program.entry].body.blocks.iter_mut() {
            for pair in 1..block.stmts.len() {
                let (left, right) = block.stmts.split_at_mut(pair);
                let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(op),
                            args,
                        },
                    ..
                } = &mut right[0]
                else {
                    continue;
                };
                if *op != RuntimeFn::PrepareRuntimeDerivedClass {
                    continue;
                }
                let [Operand::Const(Constant::Str(name)), Operand::Array(bases)] = args.as_slice()
                else {
                    continue;
                };
                let Some(plan) = targets.get(name) else {
                    continue;
                };
                let [Operand::Local(guard)] = bases.as_slice() else {
                    continue;
                };
                let Statement::Assign { dest, value } = left.last_mut().unwrap() else {
                    continue;
                };
                if dest != guard {
                    continue;
                }
                let Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::ValidateOrdinaryBase),
                    args: source,
                } = value
                else {
                    continue;
                };
                let [original] = source.as_slice() else {
                    continue;
                };
                *value = Rvalue::Use(original.clone());
                *op = RuntimeFn::PrepareSiblingClass;
                args.push(Operand::Const(Constant::Str(plan.clone())));
            }
        }
        ryupy_mir::validate::validate(program).map_err(|e| anyhow::anyhow!(e.join("\n")))?;
    }
    Ok(())
}
