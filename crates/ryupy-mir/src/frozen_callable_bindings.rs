//! 冻结公开普通函数：仅消费MIR构建时真实未守卫直调，并核同一入口实际构造与发布。
use crate::mir::*;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_hir::{FuncId, FunctionKind, StmtKind};

/// 只能由实际MIR构建签发的直调依赖。外部MIR消费者可携带，不得从公开导出名补收据。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FrozenCallableBinding {
    target: FnId,
    witnesses: Vec<FnId>,
    frozen: bool,
}
impl FrozenCallableBinding {
    /// FrozenDirect冷拒不同引用；PublicDynamic使用同一实际槽但保留真实可变语义。
    pub fn is_frozen(&self) -> bool {
        self.frozen
    }
    pub(crate) fn remap(self, map: impl Fn(FnId) -> FnId) -> Self {
        Self {
            target: map(self.target),
            witnesses: self.witnesses.into_iter().map(map).collect(),
            frozen: self.frozen,
        }
    }
}

fn contains_direct(f: &Function, target: FnId) -> bool {
    f.body.blocks.iter().any(|(_, block)| {
        block.stmts.iter().any(|s| {
            matches!(s, Statement::Assign {value: Rvalue::Call {callee: Callee::Fn(id),..},..}
            | Statement::Eval(Rvalue::Call {callee: Callee::Fn(id),..}) if *id == target)
        })
    })
}

fn ordinary_target(function: &Function, export: &ModuleExport) -> bool {
    function.function_global == Some(export.value)
        && function.definition.is_some()
        && function.env.is_none()
        && function.module_state.is_none()
        && function.signature_global.is_some()
        && matches!(function.core, FunctionCore::Ordinary | FunctionCore::TypedWithGeneric { .. })
        && function.dynamic_origin.is_none_or(|origin| origin.source_global.is_some())
        && export.guard == ExportGuard::ValueSentinel
        // 特殊模块元数据/描述符不是普通公开callable槽。
        && !export.name.starts_with("__")
}

fn valid_field(globals: &la_arena::Arena<GlobalDecl>, global: GlobalId) -> bool {
    (global.into_raw().into_u32() as usize) < globals.len()
        && globals[global].ty == MirType::Dynamic
        && globals[global].storage == crate::GlobalStorage::LegacyStatic
}

struct Publication {
    owner: FnId,
    made: Option<FnId>,
    private: Option<GlobalId>,
    count: usize,
}

// 一次真实指令遍历收集全部待认证字段；不对每个导出重复扫描整项目。
fn publications(
    functions: &la_arena::Arena<Function>,
    wanted: &FxHashSet<GlobalId>,
) -> FxHashMap<GlobalId, Publication> {
    let mut result: FxHashMap<GlobalId, Publication> = FxHashMap::default();
    for (owner, f) in functions.iter() {
        for (_, block) in f.body.blocks.iter() {
            if !block.stmts.iter().any(
                |stmt| matches!(stmt, Statement::SetGlobal {dest, ..} if wanted.contains(dest)),
            ) {
                continue;
            }
            let mut fresh = FxHashMap::default();
            for (position, stmt) in block.stmts.iter().enumerate() {
                match stmt {
                    Statement::Assign {
                        dest,
                        value: Rvalue::MakeFunction { func, .. },
                    } => {
                        fresh.insert(*dest, *func);
                    }
                    Statement::Assign { dest, .. } => {
                        fresh.remove(dest);
                    }
                    Statement::SetGlobal { dest, value } if wanted.contains(dest) => {
                        let made = match value {
                            Operand::Local(local) => fresh.get(local).copied(),
                            _ => None,
                        };
                        let private = match position.checked_sub(1).and_then(|p| block.stmts.get(p))
                        {
                            Some(Statement::SetGlobal {
                                dest: private,
                                value: Operand::Local(a),
                            }) if matches!(value, Operand::Local(b) if a == b) => Some(*private),
                            _ => None,
                        };
                        result
                            .entry(*dest)
                            .and_modify(|r| r.count += 1)
                            .or_insert(Publication {
                                owner,
                                made,
                                private,
                                count: 1,
                            });
                    }
                    _ => {}
                }
            }
        }
    }
    result
}

fn published(
    records: &FxHashMap<GlobalId, Publication>,
    entry: FnId,
    target: FnId,
    function: &Function,
    global: GlobalId,
) -> bool {
    records.get(&global).is_some_and(|p| {
        p.count == 1
            && p.owner == entry
            && p.made == Some(target)
            && function
                .dynamic_origin
                .and_then(|o| o.source_global)
                .is_none_or(|source| p.private == Some(source))
    })
}

pub(crate) fn bind(
    hir: &ryupy_hir::Module,
    program: &Program,
    map: &FxHashMap<FuncId, FnId>,
    calls: &FxHashMap<FnId, FxHashSet<FnId>>,
    mutable: &std::collections::BTreeSet<FuncId>,
    exports: &mut [ModuleExport],
) -> Vec<ryupy_base::Diagnostic> {
    let mut errors = Vec::new();
    let report = |reason: String| {
        ryupy_base::Diagnostic::error(
            ryupy_base::Span::new(hir.file, ryupy_base::TextRange::default()),
            reason,
        )
        .with_code("E0100")
    };
    if hir.info.instance_globals
        || hir.info.foreign_class_construction
        || hir.info.stock_thin_functions
        || hir.legacy_facade
    {
        return vec![report("冻结普通函数不适用当前模块执行域".into())];
    }
    let wanted: FxHashSet<_> = calls
        .keys()
        .filter_map(|id| program.functions[*id].function_global)
        .collect();
    if wanted.is_empty() {
        if !mutable.is_empty() {
            errors.push(report("可变公开函数缺少实际直调边".into()));
        }
        return errors;
    }
    let records = publications(&program.functions, &wanted);
    let mutable_targets: FxHashSet<_> = mutable.iter().map(|id| map[id]).collect();
    let actual = crate::public_callable_witness::dependencies(&program.functions, &mutable_targets);
    let main = &hir.functions[hir.main];
    let mut bound_mutable = FxHashSet::default();
    for id in &hir.top_functions {
        let function = &hir.functions[*id];
        let target = map[id];
        let frozen = !mutable.contains(id);
        let Some(callers) = calls.get(&target) else {
            continue;
        };
        if function.kind != FunctionKind::User
            || function.is_generator
            || function.is_coroutine
            || !function.closure.free.is_empty()
            || function.name.as_str().starts_with("__")
        {
            continue;
        }
        let Some(export) = exports
            .iter_mut()
            .find(|e| Some(e.value) == program.functions[target].function_global)
        else {
            continue;
        };
        let plain = main.body.root.iter().filter(|stmt|
            matches!(&main.body.stmts[**stmt].kind, StmtKind::FunctionDefaults(f) if f == id)).count() == 1;
        if !plain
            || !ordinary_target(&program.functions[target], export)
            || !valid_field(&program.globals, export.value)
            || !published(
                &records,
                program.entry,
                target,
                &program.functions[target],
                export.value,
            )
        {
            errors.push(report(format!(
                "函数 `{}` 未通过冻结公开字段的实际定义验证",
                function.name
            )));
            continue;
        }
        let mut witnesses: Vec<_> = callers
            .iter()
            .copied()
            .filter(|id| {
                if frozen {
                    contains_direct(&program.functions[*id], target)
                } else {
                    crate::public_callable_witness::coverage(
                        &program.functions[*id],
                        target,
                        &program.functions[target],
                        export.value,
                    ) == Some(true)
                }
            })
            .collect();
        witnesses.sort_by_key(|id| id.into_raw().into_u32());
        if witnesses.len() != callers.len() || witnesses.is_empty() {
            errors.push(report(format!(
                "函数 `{}` 缺少真实优化前直调边",
                function.name
            )));
            continue;
        }
        if !frozen {
            let covered = actual.get(&target).is_some_and(|edges| {
                edges.iter().all(|caller| {
                    crate::public_callable_witness::coverage(
                        &program.functions[*caller],
                        target,
                        &program.functions[target],
                        export.value,
                    )
                    .is_some()
                })
            });
            if !covered {
                errors.push(report(format!(
                    "函数 `{}` 有未受保护的实际直接调用",
                    function.name
                )));
                continue;
            }
            bound_mutable.insert(*id);
        }
        export.frozen_callable = Some(FrozenCallableBinding {
            target,
            witnesses,
            frozen,
        });
    }
    for id in mutable {
        if !bound_mutable.contains(id) {
            errors.push(report(format!(
                "函数 `{}` 缺少可变实际字段/guard收据",
                hir.functions[*id].name
            )));
        }
    }
    errors
}

// 即使优化消去直调表达式，其原语义依赖也不消失。后端仍复核真实链接字段、来源范围和发布。
pub(crate) fn validate_linked(program: &LinkedProgram, errors: &mut Vec<String>) {
    let wanted: FxHashSet<_> = program
        .modules
        .iter()
        .flat_map(|(_, m)| &m.exports)
        .filter(|e| e.frozen_callable.is_some())
        .map(|e| e.value)
        .collect();
    if wanted.is_empty() {
        return;
    }
    let records = publications(&program.functions, &wanted);
    let mutable_targets: FxHashSet<_> = program
        .modules
        .iter()
        .flat_map(|(_, m)| &m.exports)
        .filter_map(|e| e.frozen_callable.as_ref())
        .filter(|b| !b.frozen)
        .map(|b| b.target)
        .collect();
    let actual = crate::public_callable_witness::dependencies(&program.functions, &mutable_targets);
    let mut counts = FxHashMap::default();
    for export in program
        .modules
        .iter()
        .flat_map(|(_, m)| &m.exports)
        .filter(|e| wanted.contains(&e.value))
    {
        *counts.entry(export.value).or_insert(0usize) += 1;
    }
    for (owner, module) in program.modules.iter() {
        for export in &module.exports {
            let Some(binding) = &export.frozen_callable else {
                continue;
            };
            let target = binding.target;
            let same_unit = program
                .source_fn_ranges
                .get(owner.into_raw().into_u32() as usize)
                .is_some_and(|range| {
                    range.contains(&(target.into_raw().into_u32() as usize))
                        && range.contains(&(module.init.into_raw().into_u32() as usize))
                        && binding
                            .witnesses
                            .iter()
                            .all(|id| range.contains(&(id.into_raw().into_u32() as usize)))
                });
            // 第一层保守要求至少一条真实直调仍在原caller；若优化完全消去依赖，暂不承诺该域。
            let surviving = binding.witnesses.iter().any(|id| {
                (id.into_raw().into_u32() as usize) < program.functions.len()
                    && if binding.frozen {
                        contains_direct(&program.functions[*id], target)
                    } else {
                        (target.into_raw().into_u32() as usize) < program.functions.len()
                            && crate::public_callable_witness::coverage(
                                &program.functions[*id],
                                target,
                                &program.functions[target],
                                export.value,
                            ) == Some(true)
                    }
            });
            let complete = binding.frozen
                || ((target.into_raw().into_u32() as usize) < program.functions.len()
                    && program
                        .source_fn_ranges
                        .get(owner.into_raw().into_u32() as usize)
                        .is_some_and(|range| {
                            actual.get(&target).is_some_and(|edges| {
                                edges.iter().all(|caller| {
                                    range.contains(&(caller.into_raw().into_u32() as usize))
                                        && crate::public_callable_witness::coverage(
                                            &program.functions[*caller],
                                            target,
                                            &program.functions[target],
                                            export.value,
                                        )
                                        .is_some()
                                })
                            })
                        }));
            let valid = same_unit
                && surviving
                && complete
                && module.execution == crate::ModuleExecutionKind::LegacySingleton
                && !module.is_package
                && module.package.is_empty()
                && module.name != "__main__"
                && module.file_backed_by_global
                && !matches!(&module.location, crate::ModuleLocation::BundleRelative(_))
                && program.external_provider.is_none()
                && !program.candidate_modules.contains(&module.name)
                && !module.protected_exports.contains(&export.name)
                && module
                    .exports
                    .iter()
                    .filter(|e| e.name == export.name)
                    .count()
                    == 1
                && counts.get(&export.value) == Some(&1)
                && (target.into_raw().into_u32() as usize) < program.functions.len()
                && ordinary_target(&program.functions[target], export)
                && valid_field(&program.globals, export.value)
                && published(
                    &records,
                    module.init,
                    target,
                    &program.functions[target],
                    export.value,
                );
            if !valid {
                errors.push(format!(
                    "模块 `{}` 的冻结函数 `{}` 缺少真实链接发布/字段收据",
                    module.name, export.name
                ));
            }
        }
    }
}
