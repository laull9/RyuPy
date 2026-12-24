//! 只拒真正拟发射的新MI能力，不把未取得编译产物的soft/deferred来源变硬。
use ryupy_base::{Diagnostic, Ranged, Span};
use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};

/// 旧linked及sibling路在MIR后会更换构造器，不能让新普通cell利用其原MakeClass证明。
/// 这里仅从本次具体源码的原有family预留实际直属定义范围，不授予任何构造能力。
/// sibling仍需后置MIR证据；预留过多只保留此类旧语义，绝不扩大既有拒绝/签发。
pub(crate) fn class_cell_route_exclusions(
    source: &crate::modules::SourceModule,
    linked: Option<&std::collections::BTreeMap<String, String>>,
    sibling_aot: bool,
) -> Vec<ryupy_base::TextRange> {
    use ryupy_syntax::ast;
    let body = &source.parsed.module.body;
    let siblings = (sibling_aot
        && body.iter().any(|stmt| {
            matches!(stmt, ast::Stmt::ClassDef(c) if c.arguments.as_ref().is_some_and(|a| a.args.len() >= 2))
        }))
    .then(|| ryupy_hir::aot_sibling_candidates(body));
    if linked.is_none_or(|plan| plan.is_empty())
        && siblings.as_ref().is_none_or(|plan| plan.is_empty())
    {
        return Vec::new();
    }
    body.iter()
        .filter_map(|stmt| {
            let ast::Stmt::ClassDef(class) = stmt else {
                return None;
            };
            let name = class.name.as_str();
            (linked.is_some_and(|plan| plan.contains_key(name))
                || siblings
                    .as_ref()
                    .is_some_and(|plan| plan.contains_key(name)))
            .then_some(class.range())
        })
        .collect()
}

/// 仅重定向原构造调用；原冻结表达式、类体、类 cell 和延迟发布不变。
/// 任何成员缺失、签名不符或重复均整图放弃，沿用原 MI 拒绝。
pub(crate) fn select_sibling_classes(
    source: &crate::modules::SourceModule,
    program: &mut ryupy_mir::Program,
) {
    use ryupy_mir::{Constant, Operand};
    let body = &mut program.functions[program.entry].body;
    let mut calls = Vec::new();
    for (_, block) in body.blocks.iter_mut() {
        for stmt in &mut block.stmts {
            let Statement::Assign {
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(op),
                        args,
                    },
                ..
            } = stmt
            else {
                continue;
            };
            if matches!(
                op,
                RuntimeFn::MakeClass
                    | RuntimeFn::PrepareRuntimeDerivedClass
                    | RuntimeFn::PrepareOrdinaryMiClass
            ) {
                calls.push((op, args));
            }
        }
    }
    if !calls
        .iter()
        .any(|(op, _)| **op == RuntimeFn::PrepareOrdinaryMiClass)
    {
        return;
    }
    let plan = ryupy_hir::aot_sibling_candidates(&source.parsed.module.body);
    if plan.is_empty() {
        return;
    }
    let mut selected = Vec::new();
    let mut seen = std::collections::HashSet::new();
    for (op, args) in calls {
        let [
            Operand::Const(Constant::Str(name)),
            Operand::Array(bases),
            tail @ ..,
        ] = args.as_slice()
        else {
            continue;
        };
        let Some(expected) = plan.get(name) else {
            continue;
        };
        let valid = match *op {
            RuntimeFn::MakeClass => {
                bases.len() <= 1 && matches!(tail, [Operand::Const(Constant::Null)])
            }
            RuntimeFn::PrepareRuntimeDerivedClass => bases.len() == 1 && tail.is_empty(),
            RuntimeFn::PrepareOrdinaryMiClass => bases.len() >= 2 && tail.is_empty(),
            _ => false,
        };
        if !valid || !seen.insert(name.clone()) || expected.len() != bases.len() {
            return;
        }
        let keys = expected.join(",");
        // 单独标记独立根合同，避免二根类被误当成原有共享直接父类的菱形。
        let keys = if expected.len() >= 2
            && expected
                .iter()
                .all(|base| plan.get(base).is_some_and(Vec::is_empty))
        {
            format!("@roots:{keys}")
        } else {
            keys
        };
        selected.push((op, args, keys));
    }
    if selected.len() != plan.len() {
        return;
    }
    for (op, args, expected) in selected {
        *op = RuntimeFn::PrepareSiblingClass;
        args.truncate(2);
        args.push(Operand::Const(Constant::Str(expected)));
    }
}

/// 视图族独立冷入口。仅改写已经按延迟发布合同降低的模块直属构造；缺项或重复则整图保持拒绝。
#[cfg(feature = "native-abc-views")]
pub(crate) fn select_view_classes(
    source: &crate::modules::SourceModule,
    program: &mut ryupy_mir::Program,
) {
    route_view_classes(
        program,
        ryupy_hir::native_view_candidates(&source.parsed.module.body),
        |key| (RuntimeFn::PrepareNativeViewClass, key),
    );
}

pub(crate) fn select_static_view_layouts(
    source: &crate::modules::SourceModule,
    program: &mut ryupy_mir::Program,
) {
    route_view_classes(
        program,
        ryupy_hir::aot_view_layout_candidates(&source.parsed.module.body),
        |key| (RuntimeFn::PrepareSiblingClass, format!("@view:{key}")),
    );
}

// 收齐所有声明再改变 MIR；冻结的基值数组不变。缺失、重复或错误元数均不选用。
fn route_view_classes(
    program: &mut ryupy_mir::Program,
    plans: Vec<(String, usize, String)>,
    target: impl Fn(String) -> (RuntimeFn, String),
) {
    use ryupy_mir::{Constant, Operand};
    let plan: std::collections::HashMap<_, _> = plans
        .into_iter()
        .map(|(name, arity, key)| (name, (arity, key)))
        .collect();
    if plan.is_empty() {
        return;
    }
    let mut selected = Vec::new();
    let mut seen = std::collections::HashSet::new();
    for (_, block) in program.functions[program.entry].body.blocks.iter_mut() {
        for stmt in &mut block.stmts {
            let Statement::Assign {
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(op),
                        args,
                    },
                ..
            } = stmt
            else {
                continue;
            };
            if *op != RuntimeFn::PrepareOrdinaryMiClass {
                continue;
            }
            let [Operand::Const(Constant::Str(name)), Operand::Array(bases)] = args.as_slice()
            else {
                return;
            };
            let Some((arity, key)) = plan.get(name) else {
                continue;
            };
            if *arity != bases.len() || !seen.insert(name.clone()) {
                return;
            }
            selected.push((op, args, key));
        }
    }
    if selected.len() != plan.len() {
        return;
    }
    for (op, args, key) in selected {
        let (callee, label) = target(key.clone());
        *op = callee;
        args.push(Operand::Const(Constant::Str(label)));
    }
}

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

#[path = "linked_diamond.rs"]
pub(crate) mod linked_diamond;

#[cfg(test)]
#[path = "sibling_diamond_tests.rs"]
mod sibling_diamond_tests;

#[cfg(all(test, feature = "native-abc-views"))]
#[path = "native_abc_views_tests.rs"]
mod native_abc_views_tests;

#[cfg(all(test, not(feature = "native-abc-views")))]
#[path = "aot_view_layout_tests.rs"]
mod aot_view_layout_tests;
