//! 多模块合并（M2.7）。
//!
//! driver 逐模块调用 `build_program`：每个模块有自己的 arena，`FnId` / `ClassDefId` /
//! `GlobalId` 都从 0 开始，因此不能直接塞进同一个 [`LinkedProgram`]。本模块做一次
//! 「重新分配 + 改写引用」的合并：
//!
//! - 所有 ID 按模块顺序重新分配；
//! - 静态槽位名与 CLR 类型名加 `m<模块序号>_` 前缀，避免不同模块重名；
//! - 方法名（`Function::codegen_name`）同样加前缀，Python 可见名保持原样；
//! - 模块导出表里的槽位 ID 也跟着改写。
//!
//! 函数体内部的局部变量 ID 属于函数自己的 arena，不需要改写。

use crate::link_values::remap_rvalue;
use la_arena::Arena;
use rustc_hash::FxHashMap;

use crate::mir::{
    BasicBlock, Body, ClassDef, ClassDefId, FnId, Function, GlobalDecl, GlobalId, LinkedProgram,
    LocalDecl, MirType, ModuleDef, ModuleId, Operand, Program, Statement, Terminator,
};

/// 一个模块的元信息（由 driver 从模块图提供）。
#[derive(Debug, Clone)]
pub struct UnitMeta {
    pub instance_capabilities: ryupy_base::InstanceCapabilities,
    pub execution: crate::ModuleExecutionKind,
    /// 编译计划的审计原因；不作为运行时语义开关。
    pub environment_reason: String,
    /// 实际build显式注入；普通dump使用LegacyDiagnostic。
    pub location: crate::ModuleLocation,
    pub file_backed_by_global: bool,
    /// 实际源码解析分支证明的包身份，不从文件名或公开属性推断。
    pub is_package: bool,
    /// 静态异常 handler 依赖的导入别名，不允许跨模块 setter 重绑定。
    pub protected_exports: Vec<String>,
    pub name: String,
    pub package: String,
    pub file: String,
    /// 模块导出：Python 名字 → 模块内部槽位。
    pub exports: Vec<crate::mir::ModuleExport>,
}

/// 把各模块的 `Program` 合并成一个程序集级别的 IR。
///
/// `entry` 是入口模块在 `units` 里的下标（`__main__`）。
pub fn link(units: Vec<(Program, UnitMeta)>, entry: usize) -> LinkedProgram {
    link_with_origins(units, entry, None)
}

pub(crate) fn link_with_origins(
    units: Vec<(Program, UnitMeta)>,
    entry: usize,
    mut origins: Option<&mut Vec<crate::trace_lowering::LinkRemap>>,
) -> LinkedProgram {
    let mut functions: Arena<Function> = Arena::default();
    let mut classes: Arena<ClassDef> = Arena::default();
    let mut globals: Arena<GlobalDecl> = Arena::default();
    let mut modules: Arena<ModuleDef> = Arena::default();

    let mut module_ids: Vec<ModuleId> = Vec::with_capacity(units.len());
    let mut entry_init: Option<FnId> = None;

    for (unit_index, (program, meta)) in units.into_iter().enumerate() {
        let prefix = format!("m{unit_index}_");

        // 1. 先建立三张 ID 映射（只分配，不读内容）。
        let mut class_map: FxHashMap<ClassDefId, ClassDefId> = FxHashMap::default();
        for (old, _) in program.classes.iter() {
            class_map.insert(old, classes.alloc(ClassDef::placeholder()));
        }
        let mut global_map: FxHashMap<GlobalId, GlobalId> = FxHashMap::default();
        for (old, decl) in program.globals.iter() {
            global_map.insert(
                old,
                globals.alloc(GlobalDecl {
                    storage: decl.storage.clone(),
                    name: format!("{prefix}{}", decl.name),
                    ty: remap_type(&decl.ty, &class_map),
                }),
            );
        }
        let mut fn_map: FxHashMap<FnId, FnId> = FxHashMap::default();
        for (old, func) in program.functions.iter() {
            let new_id = functions.alloc(Function {
                core: Default::default(),
                is_comprehension: func.is_comprehension,
                module_state: func.module_state,
                instance_capabilities: func.instance_capabilities,
                module_state_source: func.module_state_source,
                name: func.name.clone(),
                codegen_name: format!("{prefix}{}", func.codegen_name),
                source_file: func.source_file.clone(),
                definition: func.definition.clone(),
                params: func.params.clone(),
                ret: remap_type(&func.ret, &class_map),
                body: Body {
                    direct_globals_contracts: Vec::new(),
                    source_handler_contracts: Vec::new(),
                    locals: Arena::default(),
                    blocks: Arena::default(),
                    entry: la_arena::Idx::from_raw(0.into()),
                    regions: Vec::new(),
                },
                param_meta: func
                    .param_meta
                    .iter()
                    .map(|meta| crate::mir::ParamMeta {
                        name: meta.name.clone(),
                        kind: meta.kind,
                        has_default: meta.has_default,
                        ty: remap_type(&meta.ty, &class_map),
                    })
                    .collect(),
                function_global: func.function_global.map(|g| global_map[&g]),
                specialization_identity_global: func
                    .specialization_identity_global
                    .map(|g| global_map[&g]),
                defaults_global: func.defaults_global.map(|g| global_map[&g]),
                signature_global: func.signature_global.map(|g| global_map[&g]),
                env: func.env,
                dynamic_origin: func.dynamic_origin.map(|origin| {
                    crate::mir::DynamicFunctionOrigin {
                        owner: origin.owner,
                        source_global: origin.source_global.map(|g| global_map[&g]),
                        #[cfg(feature = "native-source-generator-proof")]
                        source_proof_global: origin.source_proof_global.map(|g| global_map[&g]),
                    }
                }),
            });
            fn_map.insert(old, new_id);
        }

        // 来源槽先分配，FnId映射就绪后才回填其完整所属关系；不能保留unit内的旧序号。
        for (old, decl) in program.globals.iter() {
            if let crate::GlobalStorage::CodeSource {
                entry,
                functions: members,
                legacy_entry,
            } = &decl.storage
            {
                globals[global_map[&old]].storage = crate::GlobalStorage::CodeSource {
                    entry: fn_map[entry],
                    functions: members.iter().map(|id| fn_map[id]).collect(),
                    legacy_entry: legacy_entry.as_ref().map(|value| crate::LegacySourceEntry {
                        initial_name: value.initial_name.clone(),
                        name_global: global_map[&value.name_global],
                        #[cfg(feature = "native-type-factory")]
                        owned_calls: value
                            .owned_calls
                            .iter()
                            .map(|(f, id)| (fn_map[f], *id))
                            .collect(),
                        #[cfg(feature = "native-type-factory")]
                        owned_sites: value
                            .owned_sites
                            .iter()
                            .map(|s| crate::module_execution::OwnedSite {
                                cell_decorator: s
                                    .cell_decorator
                                    .map(|(id, g)| (fn_map[&id], global_map[&g])),
                                captured: s.captured.iter().map(|id| fn_map[id]).collect(),
                                methods: s.methods.iter().map(|id| fn_map[id]).collect(),
                                site: s.site,
                                decorated: s.decorated,
                                name: s.name.clone(),
                                binding: global_map[&s.binding],
                                metaclass: s.metaclass.map(|(id, slot)| (id, global_map[&slot])),
                            })
                            .collect(),
                    }),
                };
            }
        }
        // 2. 类定义：字段 / 基类 / 工厂槽位都要改写。
        for (old, cls) in program.classes.iter() {
            let new_id = class_map[&old];
            classes[new_id] = ClassDef {
                class_cell: cls
                    .class_cell
                    .as_ref()
                    .map(|cell| remap_class_cell(cell, &fn_map, &global_map)),
                name: cls.name.clone(),
                codegen_name: format!("{prefix}{}", cls.codegen_name),
                fields: cls
                    .fields
                    .iter()
                    .map(|(name, ty)| (name.clone(), remap_type(ty, &class_map)))
                    .collect(),
                is_value_type: cls.is_value_type,
                is_generator_state: cls.is_generator_state,
                is_dataclass: cls.is_dataclass,
                base: cls.base.map(|b| class_map[&b]),
                builtin_base: cls.builtin_base.clone(),
                is_exception: cls.is_exception,
                factory_global: cls.factory_global.map(|g| global_map[&g]),
            };
        }

        // 3. 函数体：改写操作数、调用目标与类型。
        for (old, func) in program.functions.iter() {
            let new_id = fn_map[&old];
            functions[new_id].core = match func.core {
                crate::FunctionCore::Ordinary => crate::FunctionCore::Ordinary,
                #[cfg(feature = "native-coroutines")]
                crate::FunctionCore::InstanceResume(role) => {
                    crate::FunctionCore::InstanceResume(role.rebase(&fn_map, &global_map))
                }
                crate::FunctionCore::StockThinStatic => crate::FunctionCore::StockThinStatic,
                crate::FunctionCore::TypedWithGeneric { generic } => {
                    crate::FunctionCore::TypedWithGeneric {
                        generic: fn_map[&generic],
                    }
                }
                crate::FunctionCore::GenericCompanion { canonical } => {
                    crate::FunctionCore::GenericCompanion {
                        canonical: fn_map[&canonical],
                    }
                }
                #[cfg(feature = "native-source-companion")]
                crate::FunctionCore::SourceProofCompanion {
                    canonical,
                    caller,
                    generator,
                    source,
                    actual_generator,
                    origin_generator,
                } => crate::FunctionCore::SourceProofCompanion {
                    canonical: fn_map[&canonical],
                    caller: fn_map[&caller],
                    generator: fn_map[&generator],
                    source,
                    actual_generator,
                    origin_generator,
                },
            };
            let mut locals: Arena<LocalDecl> = Arena::default();
            for (_, decl) in func.body.locals.iter() {
                locals.alloc(LocalDecl {
                    ty: remap_type(&decl.ty, &class_map),
                    name: decl.name.clone(),
                    is_cell: decl.is_cell,
                });
            }
            let body = Body {
                direct_globals_contracts: func
                    .body
                    .direct_globals_contracts
                    .iter()
                    .map(|fact| {
                        let mut fact = fact.clone();
                        fact.callee_value = remap_operand(&fact.callee_value, &global_map);
                        fact
                    })
                    .collect(),
                source_handler_contracts: crate::generator_source_handlers::remap(
                    &func.body.source_handler_contracts,
                    &global_map,
                ),
                locals,
                blocks: remap_blocks(&func.body.blocks, &fn_map, &class_map, &global_map),
                entry: func.body.entry,
                regions: func
                    .body
                    .regions
                    .iter()
                    .map(|region| crate::mir::Region {
                        source_handler_chain: region.source_handler_chain,
                        kind: match &region.kind {
                            crate::mir::RegionKind::Catch { type_names } => {
                                crate::mir::RegionKind::Catch {
                                    // 用户异常引用使用本模块的内部类型身份；不污染内建裸名。
                                    type_names: type_names
                                        .iter()
                                        .map(|name| {
                                            program
                                                .classes
                                                .iter()
                                                .find(|(_, cls)| {
                                                    cls.is_exception && cls.name == *name
                                                })
                                                .map_or_else(
                                                    || name.clone(),
                                                    |(_, cls)| {
                                                        format!("{prefix}{}", cls.codegen_name)
                                                    },
                                                )
                                        })
                                        .collect(),
                                }
                            }
                            crate::mir::RegionKind::CatchAll => crate::mir::RegionKind::CatchAll,
                            crate::mir::RegionKind::FinallyGuard => {
                                crate::mir::RegionKind::FinallyGuard
                            }
                        },
                        try_start: region.try_start,
                        try_len: region.try_len,
                        handler: region.handler,
                        exc_local: region.exc_local,
                    })
                    .collect(),
            };
            let init = fn_map[&program.entry];
            functions[new_id].body = body;
            if unit_index == entry {
                entry_init = Some(init);
            }
        }

        if let Some(origins) = origins.as_deref_mut() {
            origins.push(crate::trace_lowering::LinkRemap::new(&fn_map, &global_map));
        }
        // 4. 模块导出表。
        let exports = meta
            .exports
            .iter()
            .map(|export| crate::mir::ModuleExport {
                name: export.name.clone(),
                value: global_map[&export.value],
                guard: match export.guard {
                    crate::mir::ExportGuard::BoundFlag(flag) => {
                        crate::mir::ExportGuard::BoundFlag(global_map[&flag])
                    }
                    ref guard => guard.clone(),
                },
            })
            .collect();
        module_ids.push(modules.alloc(ModuleDef {
            instance_capabilities: meta.instance_capabilities,
            execution: meta.execution,
            environment_reason: meta.environment_reason,
            location: meta.location,
            file_backed_by_global: meta.file_backed_by_global,
            is_package: meta.is_package,
            protected_exports: meta.protected_exports,
            name: meta.name,
            package: meta.package,
            file: meta.file,
            init: fn_map[&program.entry],
            exports,
        }));
    }

    let entry_module = module_ids.get(entry).copied().unwrap_or_else(|| {
        // 空程序（理论上不会出现）：补一个空入口模块，避免 panic。
        modules.alloc(ModuleDef {
            instance_capabilities: Default::default(),
            execution: crate::ModuleExecutionKind::LegacySingleton,
            environment_reason: "existing-contract".into(),
            location: Default::default(),
            file_backed_by_global: false,
            is_package: false,
            protected_exports: Vec::new(),
            name: "__main__".to_owned(),
            package: String::new(),
            file: String::new(),
            init: entry_init.unwrap_or_else(|| functions.alloc(Function::placeholder())),
            exports: Vec::new(),
        })
    });

    LinkedProgram {
        native_modules: Default::default(),
        external_provider: None,
        candidate_modules: Vec::new(),
        optional_sources: None,
        metadata_unavailable: None,
        native_locales: None,
        distribution_metadata: None,
        trace_product: None,
        ordered_parent_read: None,
        functions,
        classes,
        globals,
        modules,
        entry: entry_module,
    }
}

pub(super) fn remap_type(ty: &MirType, class_map: &FxHashMap<ClassDefId, ClassDefId>) -> MirType {
    match ty {
        MirType::Class(id) => MirType::Class(class_map.get(id).copied().unwrap_or(*id)),
        other => other.clone(),
    }
}

fn remap_blocks(
    blocks: &Arena<BasicBlock>,
    fn_map: &FxHashMap<FnId, FnId>,
    class_map: &FxHashMap<ClassDefId, ClassDefId>,
    global_map: &FxHashMap<GlobalId, GlobalId>,
) -> Arena<BasicBlock> {
    let mut out: Arena<BasicBlock> = Arena::default();
    for (_, block) in blocks.iter() {
        out.alloc(BasicBlock {
            stmts: block
                .stmts
                .iter()
                .map(|stmt| remap_stmt(stmt, fn_map, class_map, global_map))
                .collect(),
            terminator: remap_terminator(&block.terminator, global_map),
        });
    }
    out
}

fn remap_stmt(
    stmt: &Statement,
    fn_map: &FxHashMap<FnId, FnId>,
    class_map: &FxHashMap<ClassDefId, ClassDefId>,
    global_map: &FxHashMap<GlobalId, GlobalId>,
) -> Statement {
    match stmt {
        Statement::Assign { dest, value } => Statement::Assign {
            dest: *dest,
            value: remap_rvalue(value, fn_map, class_map, global_map),
        },
        Statement::Eval(value) => {
            Statement::Eval(remap_rvalue(value, fn_map, class_map, global_map))
        }
        Statement::SetField { obj, field, value } => Statement::SetField {
            obj: remap_operand(obj, global_map),
            field: *field,
            value: remap_operand(value, global_map),
        },
        Statement::SetGlobal { dest, value } => Statement::SetGlobal {
            dest: global_map[dest],
            value: remap_operand(value, global_map),
        },
        Statement::Line(line) => Statement::Line(*line),
    }
}

fn remap_terminator(term: &Terminator, global_map: &FxHashMap<GlobalId, GlobalId>) -> Terminator {
    match term {
        Terminator::Suspend {
            value,
            resume,
            input,
            delegated,
        } => Terminator::Suspend {
            input: *input,
            delegated: *delegated,
            value: remap_operand(value, global_map),
            resume: *resume,
        },
        Terminator::Goto(bb) => Terminator::Goto(*bb),
        Terminator::Branch { cond, then_, else_ } => Terminator::Branch {
            cond: remap_operand(cond, global_map),
            then_: *then_,
            else_: *else_,
        },
        Terminator::Return(value) => {
            Terminator::Return(value.as_ref().map(|v| remap_operand(v, global_map)))
        }
        Terminator::Raise { value, cause } => Terminator::Raise {
            value: value.as_ref().map(|v| remap_operand(v, global_map)),
            cause: cause.as_ref().map(|v| remap_operand(v, global_map)),
        },
        Terminator::Unreachable => Terminator::Unreachable,
    }
}

pub(super) fn remap_operand(op: &Operand, global_map: &FxHashMap<GlobalId, GlobalId>) -> Operand {
    match op {
        Operand::Local(_) | Operand::Const(_) => op.clone(),
        Operand::Global(gid) => Operand::Global(global_map[gid]),
        Operand::Array(items) => Operand::Array(
            items
                .iter()
                .map(|item| remap_operand(item, global_map))
                .collect(),
        ),
    }
}

/// 类 cell 的函数身份随模块合并重映射，局部和块仍属于同一实际 owner。
fn remap_class_cell(
    cell: &crate::ClassCellDefinition,
    functions: &FxHashMap<FnId, FnId>,
    globals: &FxHashMap<GlobalId, GlobalId>,
) -> crate::ClassCellDefinition {
    let mut mapped = cell.clone();
    mapped.owner = functions[&cell.owner];
    if let Some(plan) = &mut mapped.lexical
        && let crate::LexicalClassPublication::Global(global) = &mut plan.publication
    {
        *global = globals[global];
    }
    for capture in &mut mapped.captures {
        capture.function = functions[&capture.function];
        if let crate::ClassCellEnvSource::GeneratorFrame { factory, .. } = &mut capture.source {
            *factory = functions[factory];
        }
    }
    mapped
}
