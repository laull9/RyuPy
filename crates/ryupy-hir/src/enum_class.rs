//! Enum/Flag的明确语法边界：Enum接标量/别名、已认证整数auto和有限直接方法，Flag额外接非负整数的位运算。
//! 不推测动态元类行为，成员仍在类命名空间按源码顺序求值。
use crate::hir::Name;
use rustc_hash::FxHashSet;
use ryupy_base::{Diagnostic, FileId, Ranged, Span};
use ryupy_syntax::ast;

pub(crate) fn members(
    class: &ast::StmtClassDef,
    flag: bool,
    globals: &crate::scope::GlobalScope,
    automatic: &mut rustc_hash::FxHashMap<ryupy_base::TextRange, u32>,
    line_starts: &[usize],
    file: FileId,
    diagnostics: &mut Vec<Diagnostic>,
) -> Vec<Name> {
    let mut members = Vec::new();
    let mut assigned = FxHashSet::default();
    let mut integers = true;
    let mut uses_auto = false;
    for stmt in &class.body {
        let problem = match stmt {
            ast::Stmt::Pass(_) => None,
            ast::Stmt::Expr(expr) if matches!(&*expr.value, ast::Expr::StringLiteral(_)) => None,
            ast::Stmt::Assign(assign) if assign.targets.len() == 1 => {
                if let ast::Expr::Name(target) = &assign.targets[0] {
                    let name = Name::from(target.id.as_str());
                    // RHS 在写目标之前取名；此前同名成员或方法遮蔽模块导入。
                    let auto = !flag && enum_auto(&assign.value, globals, &assigned);
                    uses_auto |= auto;
                    integers &= !matches!(
                        &*assign.value,
                        ast::Expr::StringLiteral(_) | ast::Expr::NoneLiteral(_)
                    );
                    if special(name.as_str()) {
                        Some("暂不支持Enum特殊名字或元类配置")
                    } else if !assigned.insert(name.clone()) {
                        Some("Enum成员/方法名字不能重复声明")
                    } else if flag && !flag_value(&assign.value, &members, 0) {
                        Some("Flag成员仅支持非负整数字面量、此前成员及有限|/&/^组合")
                    } else if uses_auto && !integers {
                        Some("Enum auto() 仅支持整数域")
                    } else if !flag && !auto && !literal_or_alias(&assign.value, &members) {
                        Some("Enum成员仅支持int/str/bool/None字面量及此前成员别名")
                    } else {
                        if auto {
                            let line = line_starts.partition_point(|&pos| {
                                pos <= assign.value.range().start().to_usize()
                            });
                            automatic.insert(assign.range, line as u32);
                        }
                        members.push(name);
                        None
                    }
                } else {
                    Some("Enum成员只支持单名字赋值")
                }
            }
            ast::Stmt::FunctionDef(function) => {
                let name = Name::from(function.name.as_str());
                let supported_hook = !flag
                    && !function.is_async
                    && matches!(
                        name.as_str(),
                        "__repr__" | "__bool__" | "__lt__" | "__le__" | "__gt__" | "__ge__"
                    );
                if (special(name.as_str()) && !supported_hook)
                    || matches!(name.as_str(), "name" | "value")
                {
                    Some("暂不支持Enum特殊方法、构造钩子或覆盖name/value描述符")
                } else if !function.decorator_list.is_empty() {
                    Some("暂不支持Enum方法装饰器，不能静默遗漏装饰后变成的成员")
                } else if !assigned.insert(name) {
                    Some("Enum成员/方法名字不能重复声明")
                } else {
                    None
                }
            }
            _ => Some("暂不支持该Enum类体语句，不能作为普通类静默执行"),
        };
        if let Some(problem) = problem {
            diagnostics
                .push(Diagnostic::error(Span::new(file, stmt.range()), problem).with_code("E0100"));
        }
    }
    members
}
fn special(name: &str) -> bool {
    name.starts_with("__") || (name.starts_with('_') && name.ends_with('_')) || name == "mro"
}
fn literal_or_alias(expr: &ast::Expr, members: &[Name]) -> bool {
    match expr {
        ast::Expr::StringLiteral(_) | ast::Expr::BooleanLiteral(_) | ast::Expr::NoneLiteral(_) => {
            true
        }
        ast::Expr::NumberLiteral(number) => matches!(number.value, ast::Number::Int(_)),
        ast::Expr::UnaryOp(unary)
            if matches!(unary.op, ast::UnaryOp::UAdd | ast::UnaryOp::USub) =>
        {
            matches!(&*unary.operand, ast::Expr::NumberLiteral(number) if matches!(number.value, ast::Number::Int(_)))
        }
        ast::Expr::Name(name) => members
            .iter()
            .any(|member| member.as_str() == name.id.as_str()),
        _ => false,
    }
}

/// 有界递归只验证已由解析器接受的表达式形状，不重复计算成员值或提前执行Python代码。
fn flag_value(expr: &ast::Expr, members: &[Name], depth: usize) -> bool {
    if depth > 128 {
        return false;
    }
    match expr {
        ast::Expr::NumberLiteral(number) => matches!(number.value, ast::Number::Int(_)),
        ast::Expr::BooleanLiteral(_) => true,
        ast::Expr::Name(name) => members
            .iter()
            .any(|member| member.as_str() == name.id.as_str()),
        ast::Expr::UnaryOp(unary) if matches!(unary.op, ast::UnaryOp::UAdd) => {
            matches!(&*unary.operand, ast::Expr::NumberLiteral(number) if matches!(number.value, ast::Number::Int(_)))
        }
        ast::Expr::BinOp(binary)
            if matches!(
                binary.op,
                ast::Operator::BitOr | ast::Operator::BitAnd | ast::Operator::BitXor
            ) =>
        {
            flag_value(&binary.left, members, depth + 1)
                && flag_value(&binary.right, members, depth + 1)
        }
        _ => false,
    }
}

/// 不按 auto 拼写推断身份；沿用原生基类导入见证，限制为直接别名或单段模块属性。
fn enum_auto(
    expr: &ast::Expr,
    globals: &crate::scope::GlobalScope,
    assigned: &FxHashSet<Name>,
) -> bool {
    let ast::Expr::Call(call) = expr else {
        return false;
    };
    if !call.arguments.args.is_empty() || !call.arguments.keywords.is_empty() {
        return false;
    }
    let Some((root, path)) = crate::exception_imports::attribute_path(&call.func) else {
        return false;
    };
    let key = Name::from(root);
    !assigned.contains(&key)
        && globals
            .exception_imports
            .get(&key)
            .is_some_and(|import| import.resolve_enum_auto(&path, call.range().start()))
}
