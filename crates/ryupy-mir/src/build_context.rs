//! 函数 MIR 构建上下文初始化；保持局部、环境、类定义 cell 的身份分别保存。
use crate::build::{FunctionBuilder, ty_to_mir};
use crate::{BasicBlock, BlockId, FnId, GlobalDecl, Statement, Terminator};
use la_arena::Arena;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_hir::{Module, ModuleVarId};
use ryupy_ty::ModuleTypes;
impl<'a> FunctionBuilder<'a> {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn new(
        hir: &'a Module,
        types: &'a ModuleTypes,
        fn_map: &'a FxHashMap<ryupy_hir::FuncId, FnId>,
        fn_globals: &'a FxHashMap<ryupy_hir::FuncId, crate::mir::GlobalId>,
        fn_defaults: &'a FxHashMap<ryupy_hir::FuncId, Option<crate::mir::GlobalId>>,
        fn_sources: &'a FxHashMap<ryupy_hir::FuncId, crate::mir::GlobalId>,
        class_map: &'a FxHashMap<ryupy_hir::ClassId, crate::mir::ClassDefId>,
        hir_class_globals: &'a FxHashMap<ryupy_hir::ClassId, crate::mir::GlobalId>,
        class_factories: &'a FxHashMap<crate::mir::ClassDefId, crate::mir::GlobalId>,
        module_vars: &'a FxHashMap<ModuleVarId, crate::mir::GlobalId>,
        module_bound_flags: &'a FxHashMap<crate::mir::GlobalId, crate::mir::GlobalId>,
        globals: &'a Arena<GlobalDecl>,
        current_hir_fn: ryupy_hir::FuncId,
    ) -> Self {
        let mut blocks = Arena::default();
        let entry = blocks.alloc(BasicBlock {
            stmts: Vec::new(),
            terminator: Terminator::Unreachable,
        });
        Self {
            eager_delete_slots: &[],
            trace_product: false,
            trace_expressions: None,
            module_state: None,
            hir,
            types: crate::core_types::CoreTypes::ordinary(types),
            fn_map,
            fn_globals,
            fn_defaults,
            fn_sources,
            #[cfg(feature = "native-source-companion")]
            companion_calls: None,
            #[cfg(feature = "native-source-companion")]
            companion_body: None,
            class_map,
            #[cfg(feature = "native-type-factory")]
            owned_declarations: FxHashMap::default(),
            hir_class_globals,
            class_factories,
            module_vars,
            module_bound_flags,
            globals,
            current_hir_fn,
            locals: Arena::default(),
            blocks,
            entry,
            current_bb: entry,
            local_map: FxHashMap::default(),
            function_locals_cache: None,
            assigned_locals: FxHashSet::default(),
            checked_read_slots: checked_read_slots(
                &hir.functions[current_hir_fn],
                hir.info.instance_globals
                    && hir.info.instance_capabilities.ordinary_name_handlers
                    && !hir.info.instance_capabilities.provider_namespace,
            ),
            reported_unbound: FxHashSet::default(),
            loop_stack: Vec::new(),
            diagnostics: Vec::new(),
            regions: Vec::new(),
            direct_globals_contracts: Vec::new(),
            source_handler_contracts: Vec::new(),
            protected_stack: Vec::new(),
            finally_stack: Vec::new(),
            flow_kind: None,
            retval: None,
            actions: Vec::new(),
            epilogue: None,
            epilogue_jumps: Vec::new(),
            ret_ty: ty_to_mir(&types.sigs[current_hir_fn].ret),
            frame_depth: None,
            env: None,
            dynamic_owner: None,
            class_namespace: None,
            lexical_namespace: false,
            class_cell: None,
            lexical_cell_stack: Vec::new(),
            class_cells: Vec::new(),
        }
    }
}

impl FunctionBuilder<'_> {
    pub(crate) fn new_block(&mut self) -> BlockId {
        self.blocks.alloc(BasicBlock {
            stmts: Vec::new(),
            terminator: Terminator::Unreachable,
        })
    }

    pub(crate) fn push_stmt(&mut self, stmt: Statement) {
        self.blocks[self.current_bb].stmts.push(stmt);
    }

    pub(crate) fn is_current_unterminated(&self) -> bool {
        matches!(
            self.blocks[self.current_bb].terminator,
            Terminator::Unreachable
        )
    }

    pub(crate) fn terminate_current(&mut self, term: Terminator) {
        if self.is_current_unterminated() {
            self.blocks[self.current_bb].terminator = term;
        }
    }
}

fn checked_read_slots(
    function: &ryupy_hir::Function,
    instance: bool,
) -> FxHashSet<ryupy_hir::LocalId> {
    // 所有会被赋值表达式改写的槽都在读点取快照；不能将先前操作数保留为活动槽。
    let mut checked = FxHashSet::default();
    for (_, expr) in function.body.exprs.iter() {
        if let ryupy_hir::ExprKind::NamedLocal { target, .. } = expr.kind {
            checked.insert(target);
        }
    }
    // 实例普通函数的 handler 可能经异常、回边或 finally 越过重绑，不能复用“已赋值”。
    if (function.is_generator || instance)
        && (!function.is_coroutine || (cfg!(feature = "native-coroutines") && instance))
    {
        // 只看本帧的语句 arena，不按名字扫描其它函数或闭包。
        for (_, stmt) in function.body.stmts.iter() {
            if let ryupy_hir::StmtKind::Delete(targets) = &stmt.kind {
                for &target in targets {
                    if let ryupy_hir::ExprKind::Local(local) = function.body.exprs[target].kind {
                        checked.insert(local);
                    }
                }
            }
        }
    }
    checked
}
