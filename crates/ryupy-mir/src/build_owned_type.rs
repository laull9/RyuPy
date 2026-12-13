//! 仅接纳静态模块真实定义点。私有类体 frame 不能写入公开槽，装饰结束后只存一次。
use crate::build::FunctionBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};
use ryupy_hir::{Binding, ClassBase, ClassId};

impl FunctionBuilder<'_> {
    pub(super) fn build_owned_type(&mut self, id: ClassId) {
        let cls = &self.hir.classes[id];
        if self.current_hir_fn != self.hir.main
            || self.module_state.is_some()
            || self.hir.info.foreign_class_construction
            || self.hir.info.instance_capabilities.provider_namespace
            || (cls.has_class_cell
                && matches!(cls.base, Some(ClassBase::Runtime(expr))
                if matches!(self.hir.functions[self.current_hir_fn].body.exprs[expr].kind,
                    ryupy_hir::ExprKind::Builtin(ryupy_hir::Builtin::Type))))
            || cls.has_annotations
            || cls.is_dataclass
            || cls.is_exception
            || cls.decorated_binding.is_none()
            || cls.enum_members.is_some()
            || cls.ordinary_mi_bases.is_some()
            || cls.dataclass_template.is_some()
            || !matches!(cls.base, None | Some(ClassBase::Runtime(_)))
        {
            self.diagnostics.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(self.hir.file, cls.range),
                    "未签发的元类类体/作用域",
                )
                .with_code("E0300"),
            );
            return;
        }
        let name = cls.name.to_string();
        let base = cls.base;
        let meta = cls.factory_meta;
        let target = cls.decorated_binding.expect("validated module binding");
        let items = cls.body.clone();
        let decorators = self.prepare_decorators(&cls.decorators.clone());
        let bases = match base {
            Some(ClassBase::Runtime(expr)) => vec![self.freeze_expression(expr)],
            _ => vec![],
        };
        // 实际值在求值点加载；旧引用只校验，绝对不能作为回退目标。
        let explicit = if let Some((slot, declaration)) = meta {
            let Some(&witness) = self.owned_declarations.get(&declaration) else {
                self.diagnostics.push(
                    ryupy_base::Diagnostic::error(
                        ryupy_base::Span::new(self.hir.file, self.hir.classes[id].range),
                        "元类声明不支配使用点",
                    )
                    .with_code("E0300"),
                );
                return;
            };
            vec![
                self.expr_builder().build_module_name(slot),
                Operand::Local(witness),
            ]
        } else {
            vec![]
        };
        // 新建 cell 仅作为私有后缀传递，不接收用户命名空间成员。
        let original = self.alloc_temp(MirType::Dynamic);
        let cell = self.begin_class_cell(id, original);
        let mut explicit = explicit;
        if let Some(local) = cell {
            explicit.push(Operand::Local(local));
        }
        let frame = self.expr_builder().runtime_call(
            RuntimeFn::PrepareOwnedType,
            vec![
                Operand::Const(Constant::Str(name)),
                Operand::Array(bases),
                Operand::Array(explicit),
                Operand::Const(Constant::I64(i64::from(id.into_raw().into_u32()))),
            ],
            MirType::Dynamic,
        );
        let cleanup = self.begin_class_cleanup();
        let saved = self.class_namespace.replace(frame.clone());
        let mode = std::mem::replace(&mut self.lexical_namespace, true);
        let outer = std::mem::replace(&mut self.class_cell, cell.map(|c| (id, Operand::Local(c))));
        if let Some(local) = cell {
            self.lexical_cell_stack.push((id, Operand::Local(local)));
        }
        self.build_class_items(&items, frame.clone(), false);
        if cell.is_some() {
            self.lexical_cell_stack.pop();
        }
        self.class_cell = outer;
        self.class_namespace = saved;
        self.lexical_namespace = mode;
        self.push_stmt(Statement::Assign {
            dest: original,
            value: Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::LexicalClassFinish),
                args: vec![frame.clone()],
            },
        });
        if let Some(local) = cell {
            self.push_stmt(Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceClassCellGuard),
                args: vec![Operand::Local(original)],
            }));
            self.push_stmt(Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::CellSet),
                args: vec![Operand::Local(local), Operand::Local(original)],
            }));
            let published = self.apply_decorators(Operand::Local(original), decorators, false);
            if let Operand::Local(value) = &published
                && let Some((_, plan)) = self.class_cells.iter_mut().find(|(_, p)| p.cell == local)
            {
                plan.completion = self.current_bb;
                plan.published_class = *value;
            }
            let Operand::Local(namespace) = &frame else {
                unreachable!()
            };
            self.publish_lexical_class(
                ryupy_hir::LexicalBinding::Outer(Binding::ModuleVar(target)),
                published,
                *namespace,
                cell,
            );
            self.end_class_cleanup(cleanup, frame);
            return;
        }
        self.end_class_cleanup(cleanup, frame);
        if let Some(ClassBase::Runtime(expr)) = base
            && matches!(
                self.hir.functions[self.current_hir_fn].body.exprs[expr].kind,
                ryupy_hir::ExprKind::Builtin(ryupy_hir::Builtin::Type)
            )
            && decorators.is_empty()
        {
            self.owned_declarations.insert(id, original);
        }
        let published = self.apply_decorators(Operand::Local(original), decorators, false);
        self.store_binding(Binding::ModuleVar(target), published, &MirType::Dynamic);
    }
}
