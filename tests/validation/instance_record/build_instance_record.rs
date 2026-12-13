//! 显式包初始化器的纯字段记录。类体仍使用既有 class items 和 lexical namespace，
//! 私壳在准备时已经建立空注解字典，不再替换；成功终结后仅发布一次。
use crate::build::FunctionBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};
use ryupy_hir::{Binding, ClassBase, ClassId, ClassItemKind, ExprKind, StmtKind};

impl FunctionBuilder<'_> {
    pub(super) fn build_instance_record(&mut self, id: ClassId) {
        let cls = &self.hir.classes[id];
        let info = &self.hir.info;
        let body = &self.hir.functions[self.hir.main].body;
        let slot = match cls.base {
            Some(ClassBase::Runtime(expr)) => match body.exprs[expr].kind {
                ExprKind::ModuleVar(slot) => Some(slot),
                _ => None,
            },
            _ => None,
        };
        // 再按真实语句和 binding 核对导入槽，不能把同名的另一个模块/别名当作原始根。
        let issued = slot.is_some_and(|slot| {
            body.root.windows(2).any(|pair| {
                matches!(body.stmts[pair[1]].kind, StmtKind::ClassDef(next) if next == id)
                    && matches!(&body.stmts[pair[0]].kind,
                        StmtKind::ImportFrom { module, names, relative: None, star_explicit: None }
                        if module == "typing" && matches!(names.as_slice(),
                            [(name, Binding::ModuleVar(imported))] if name == "NamedTuple" && *imported == slot))
            })
        });
        let (Some(state), Some(target), Some(slot), true) = (
            self.module_state,
            cls.decorated_binding,
            slot,
            issued
                && self.current_hir_fn == self.hir.main
                && info.instance_globals
                && info.package == info.name
                && !info.package.is_empty()
                && !info.foreign_class_construction
                && !info.introspection_profile
                && !cls.has_class_cell
                && cls.decorators.is_empty()
                && cls.ordinary_mi_bases.is_none()
                && !cls.body.is_empty()
                && cls.body.iter().all(|item| matches!(item.kind, ClassItemKind::Annotation { .. })),
        ) else {
            self.diagnostics.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(self.hir.file, cls.range),
                    "实例记录类缺少相邻的单根导入或纯字段声明",
                )
                .with_code("E0300"),
            );
            return;
        };
        let items = cls.body.clone();
        let name = cls.name.to_string();
        self.push_stmt(Statement::Eval(Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::InstanceClassGuard),
            args: vec![Operand::Local(state)],
        }));
        let Some(Operand::Local(context)) = self.expr_builder().capture_definition_context() else {
            unreachable!("已核验的模块入口必须保存类体上下文")
        };
        // 读一次实例真实槽，调用结果已是独立 Dynamic 临时。
        let root = self.expr_builder().build_module_name(slot);
        let frame = self.expr_builder().runtime_call(
            RuntimeFn::InstanceRecordPrepare,
            vec![
                Operand::Const(Constant::Str(name.clone())),
                Operand::Const(Constant::Str(name)),
                Operand::Local(context),
                root,
            ],
            MirType::Dynamic,
        );
        let outer = self.module_state.replace(context);
        let previous = self.class_namespace.replace(frame.clone());
        let kind = std::mem::replace(&mut self.lexical_namespace, true);
        self.build_class_items(&items, frame.clone(), false);
        self.lexical_namespace = kind;
        self.class_namespace = previous;
        self.module_state = outer;
        let class = self.expr_builder().runtime_call(
            RuntimeFn::LexicalClassFinish,
            vec![frame],
            MirType::Dynamic,
        );
        self.store_binding(Binding::ModuleVar(target), class, &MirType::Dynamic);
    }
}
