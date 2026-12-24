//! 普通直属根类仅为实际词法类名读取提供定义作用域；不签发布局、构造或模块权限。
use crate::hir::{ClassId, Name};
use crate::scope::{GlobalScope, Resolution};
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};

#[derive(Default)]
struct Demand {
    read: bool,
    nested_class: bool,
    unsupported: bool,
}
impl<'a> Visitor<'a> for Demand {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        if matches!(stmt, ast::Stmt::ClassDef(_)) {
            self.nested_class = true;
            return;
        }
        if matches!(stmt, ast::Stmt::FunctionDef(f) if f.is_async) {
            self.unsupported = true;
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Name(n)
            if n.id.as_str() == "__class__" && n.ctx == ast::ExprContext::Load)
        {
            self.read = true;
        }
        if matches!(
            expr,
            ast::Expr::Yield(_)
                | ast::Expr::YieldFrom(_)
                | ast::Expr::Await(_)
                | ast::Expr::Generator(_)
        ) {
            self.unsupported = true;
        }
        walk_expr(self, expr);
    }
}

fn scalar(expr: &ast::Expr) -> bool {
    matches!(
        expr,
        ast::Expr::StringLiteral(_)
            | ast::Expr::NumberLiteral(_)
            | ast::Expr::BooleanLiteral(_)
            | ast::Expr::NoneLiteral(_)
    )
}
fn module_class_name(expr: &ast::Expr) -> bool {
    matches!(expr, ast::Expr::Name(n) if n.id.as_str() == "__class__")
}
fn preceding_scalar(stmt: Option<&ast::Stmt>) -> bool {
    matches!(stmt, Some(ast::Stmt::Assign(a))
        if matches!(a.targets.as_slice(), [at] if module_class_name(at))
            && scalar(&a.value))
}
fn descriptor(name: &str) -> bool {
    matches!(name, "property" | "staticmethod" | "classmethod")
}

// 只为现有普通方法时序提供词法scope。未知方法装饰、布局/hook或定义期复杂表达式留原路径。
fn simple_method(f: &ast::StmtFunctionDef, stable: &impl Fn(&str) -> bool) -> bool {
    !f.is_async
        && f.type_params.is_none()
        && (!f.name.as_str().starts_with("__")
            || matches!(f.name.as_str(), "__init__" | "__call__" | "__repr__"))
        && !descriptor(f.name.as_str())
        && f.returns.is_none()
        && f.parameters.iter().all(|arg| arg.annotation().is_none())
        && f.parameters.iter_non_variadic_params().all(|arg| {
            arg.default
                .as_deref()
                .is_none_or(|expr| scalar(expr) || module_class_name(expr))
        })
        && match f.decorator_list.as_slice() {
            [] => true,
            [d] => matches!(&d.expression, ast::Expr::Name(n)
                if descriptor(n.id.as_str()) && stable(n.id.as_str())),
            _ => false,
        }
}

// 不让新cell使既有反射字典布局失去选择资格。对潜在反射入口先保留旧策略。
struct Reflection(bool);
impl<'a> Visitor<'a> for Reflection {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Name(n) if matches!(n.id.as_str(), "vars" | "getattr" | "setattr" | "delattr"))
            || matches!(expr, ast::Expr::Attribute(a) if matches!(a.attr.as_str(), "__dict__" | "vars" | "getattr" | "setattr" | "delattr"))
        {
            self.0 = true;
        }
        walk_expr(self, expr);
    }
}

/// 候选来自真实顶层 ClassDef 的 ClassId；最终 free/cell 所属仍由原完整闭包分析确定。
pub(crate) fn scopes(
    body: &[ast::Stmt],
    definitions: &FxHashMap<TextRange, ClassId>,
    globals: &GlobalScope,
    exclusions: &[TextRange],
) -> FxHashMap<TextRange, ClassId> {
    if globals.instance_globals || globals.foreign_class_construction || globals.provider_namespace
    {
        return FxHashMap::default();
    }
    let mut reflection = Reflection(false);
    reflection.visit_body(body);
    if reflection.0 {
        return FxHashMap::default();
    }
    let candidates: Vec<_> = body
        .iter()
        .enumerate()
        .filter_map(|(index, stmt)| {
            let ast::Stmt::ClassDef(class) = stmt else {
                return None;
            };
            let id = *definitions.get(&class.range())?;
            // 只在所属源码的真实ClassId/定义范围被旧构造路预留时，保其原词法行为。
            if exclusions.contains(&class.range())
                || class.type_params.is_some()
                || class
                    .arguments
                    .as_ref()
                    .is_some_and(|a| !a.args.is_empty() || !a.keywords.is_empty())
                || globals.ordinary_mi.contains(&class.range())
            {
                return None;
            }
            let mut demand = Demand::default();
            for item in &class.body {
                if let ast::Stmt::FunctionDef(method) = item {
                    demand.visit_body(&method.body);
                }
            }
            (demand.read && !demand.nested_class && !demand.unsupported)
                .then_some((index, class, id))
        })
        .collect();
    if candidates.is_empty() || crate::linked_diamond::has_open_bindings(body) {
        return FxHashMap::default();
    }
    let (writes, attrs) = crate::exception_imports::binding_writes(body);
    let imports = crate::imports::collect_all_imports(body, "");
    let bindings: FxHashSet<_> = imports
        .iter()
        .map(|request| Name::from(request.bind.as_str()))
        .collect();
    let builtin_modules: FxHashSet<_> = imports
        .iter()
        .filter(|request| request.module == "builtins" && request.name.is_none())
        .map(|request| Name::from(request.bind.as_str()))
        .collect();
    let builtin_scope = Name::from("__builtins__");
    let stable = |key: &str| {
        let name = Name::from(key);
        !globals.names.contains_key(&name)
            && !globals.dynamic_names.contains(&name)
            && !writes.contains(&name)
            && !bindings.contains(&name)
            && !writes.contains(&builtin_scope)
            && !attrs.contains_key(&builtin_scope)
            && builtin_modules
                .iter()
                .all(|module| !attrs.contains_key(module))
    };
    candidates
        .into_iter()
        .filter_map(|(index, class, id)| {
            // 原类构造普通且cell填充先于已有用户装饰返回；不接受专用dataclass或未知factory语法。
            if !class.decorator_list.iter().all(|d| {
                !globals.dataclass_markers.contains(&d.expression.range())
                    && matches!(&d.expression, ast::Expr::Name(n)
                        if matches!(globals.names.get(&Name::from(n.id.as_str())), Some(Resolution::Func(_)))
                            && !writes.contains(&Name::from(n.id.as_str()))
                            && !bindings.contains(&Name::from(n.id.as_str())))
            }) {
                return None;
            }
            let class_value = class.decorator_list.is_empty()
                && preceding_scalar(index.checked_sub(1).and_then(|i| body.get(i)));
            if !class.body.iter().all(|item| match item {
                ast::Stmt::Pass(_) => true,
                ast::Stmt::Expr(e) => matches!(&*e.value, ast::Expr::StringLiteral(_)),
                ast::Stmt::Assign(a) => {
                    matches!(a.targets.as_slice(), [ast::Expr::Name(n)]
                        if (!n.id.starts_with("__") || n.id.as_str() == "__class__")
                            && !descriptor(n.id.as_str()))
                        && (scalar(&a.value) || class_value && module_class_name(&a.value))
                }
                ast::Stmt::FunctionDef(f) => simple_method(f, &stable),
                _ => false,
            }) {
                return None;
            }
            Some((class.range(), id))
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn route_exclusion_is_the_exact_top_level_definition_not_a_name_or_module() {
        let source = "class Root:\n    def defining(self): return __class__\nclass Fresh:\n    def defining(self): return __class__\ndef make():\n    class Root:\n        def defining(self): return __class__\n    return Root\n";
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("routes.py", source);
        let (parsed, errors) = ryupy_syntax::parse(file, source);
        assert!(errors.is_empty(), "{errors:?}");
        let ast::Stmt::ClassDef(root) = &parsed.module.body[0] else {
            unreachable!();
        };
        let selected = root.range();
        let ast::Stmt::FunctionDef(method) = &root.body[0] else {
            unreachable!();
        };
        for (range, suppressed) in [(selected, true), (method.range(), false)] {
            let (hir, errors) = crate::lower::lower_with_file_role_and_class_routes(
                None,
                #[cfg(feature = "native-forward")]
                None,
                &parsed,
                &crate::ModuleInfo::default(),
                source,
                &[],
                &Default::default(),
                false,
                false,
                false,
                false,
                &[range],
            );
            assert!(errors.is_empty(), "{errors:?}");
            let actual = hir
                .classes
                .iter()
                .find(|(_, c)| c.range == selected)
                .unwrap()
                .1;
            assert_eq!(actual.has_class_cell, !suppressed);
            assert!(
                hir.classes
                    .iter()
                    .any(|(_, c)| c.name.as_str() == "Fresh" && c.has_class_cell)
            );
            assert!(hir.classes.iter().any(|(_, c)| c.name.as_str() == "Root"
                && c.lexical.is_some()
                && c.has_class_cell));
        }
    }
}
