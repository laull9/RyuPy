//! 只拒真正拟发射的新MI能力，不把未取得编译产物的soft/deferred来源变硬。
use ryupy_base::{Diagnostic, Ranged, Span};
use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};

pub(crate) fn reject_emitted_aot(
    session: &mut crate::Session,
    source: &crate::modules::SourceModule,
    program: &ryupy_mir::Program,
    native_abc: bool,
    lexical_dict_markers: bool,
) {
    let plans =
        std::cell::LazyCell::new(|| ryupy_hir::aot_abc_candidates(&source.parsed.module.body));
    let legacy =
        session.cpython_provider.is_none() && session.cpython_provider_state.plan.is_none();
    let allow_abc = native_abc && legacy;
    let has_mi = program.functions.iter().any(|(id, function)| {
        function.body.blocks.iter().any(|(_, block)| {
            block.stmts.iter().any(|statement| {
                let value = match statement {
                    Statement::Assign { value, .. } | Statement::Eval(value) => value,
                    _ => return false,
                };
                match value {
                    Rvalue::Call { callee: Callee::Runtime(RuntimeFn::PrepareOrdinaryMiClass), args } => {
                        !allow_abc || id != program.entry || !matches!(args.as_slice(),
                            [ryupy_mir::Operand::Const(ryupy_mir::Constant::Str(name)),ryupy_mir::Operand::Array(bases)]
                            if plans.iter().any(|(candidate,arity)| candidate == name && *arity == bases.len()))
                    },
                    // 完整 HIR 族通过后也只放行函数内二基；真实布局仍由词法 frame 核对。
                    Rvalue::Call { callee: Callee::Runtime(RuntimeFn::LexicalClassPrepare), args } =>
                        matches!(args.get(3), Some(ryupy_mir::Operand::Array(bases)) if bases.len() > 1
                            && !(legacy && lexical_dict_markers && id != program.entry && bases.len() == 2)),
                    Rvalue::Call { callee: Callee::Runtime(RuntimeFn::ForeignClassPrepare), args } =>
                        matches!(args.get(2), Some(ryupy_mir::Operand::Array(bases)) if bases.len() > 1),
                    _ => false,
                }
            })
        })
    });
    if has_mi {
        session.diagnostics.push(
            Diagnostic::error(
                Span::new(source.parsed.file, source.parsed.module.range()),
                "普通多继承C3当前仅支持Legacy JIT；NativeAOT尚未验证",
            )
            .with_code("E0100"),
        );
    }
}

/// 所有词法多基位置必须满足同一窄合同，不按类名、文件名或路径匹配。
/// 基值在 MIR 中仍从原表达式依序冻结，词法 frame 另行拒绝非字典首基。
pub(crate) fn lexical_dict_markers(module: &ryupy_hir::Module) -> bool {
    use ryupy_hir::{Binding, Class, ClassBase, ClassItemKind, ExprKind, LexicalBinding, Literal};
    if module.info.instance_globals || module.info.foreign_class_construction {
        return false;
    }
    let plain = |class: &Class, body: &ryupy_hir::Body| {
        !class.is_dataclass
            && !class.is_exception
            && !class.has_annotations
            && !class.has_class_cell
            && class.decorators.is_empty()
            && class.body.iter().all(|item| {
                let id = match &item.kind {
                    ClassItemKind::Attr { name, value } if name.as_str() == "__doc__" => *value,
                    ClassItemKind::Expr(id) => *id,
                    _ => return false,
                };
                matches!(body.exprs[id].kind, ExprKind::Literal(Literal::Str(_)))
            })
    };
    let mut found = false;
    for (_, class) in module.classes.iter() {
        let (Some(def), Some(bases)) = (&class.lexical, &class.ordinary_mi_bases) else {
            continue;
        };
        let (Some(owner), [provider, marker]) = (def.owner, bases.as_slice()) else {
            return false;
        };
        if owner == module.main
            || !matches!(def.target, Some(LexicalBinding::Outer(Binding::Local(_))))
        {
            return false;
        }
        let body = &module.functions[owner].body;
        if !plain(class, body) {
            return false;
        }
        let ExprKind::Attribute { base, .. } = body.exprs[*provider].kind else {
            return false;
        };
        if !matches!(body.exprs[base].kind, ExprKind::Local(_)) {
            return false;
        }
        let ExprKind::Class(id) = body.exprs[*marker].kind else {
            return false;
        };
        let tag = &module.classes[id];
        if tag.lexical.is_some()
            || tag.ordinary_mi_bases.is_some()
            || !matches!(tag.base, None | Some(ClassBase::Builtin("object")))
            || !plain(tag, &module.functions[module.main].body)
        {
            return false;
        }
        found = true;
    }
    found
}
