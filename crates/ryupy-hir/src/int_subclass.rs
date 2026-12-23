//! 直接继承 int 的被动类体：排除实例模块、外部类、元类及数值槽重写。
//! 不读包名、类名、参数名。类定义位置只给出候选，CLR 仍需核对实际基类对象。
use crate::hir::{ModuleVarId, Name};
use crate::scope::GlobalScope;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_syntax::ast;

pub(super) fn register(
    statements: &[ast::Stmt],
    globals: &mut GlobalScope,
    vars: &FxHashMap<Name, ModuleVarId>,
    declared: &FxHashSet<Name>,
) {
    if globals.instance_globals || globals.provider_namespace || globals.foreign_class_construction
    {
        return;
    }
    let (writes, _) = crate::exception_imports::binding_writes(statements);
    let imports = crate::imports::collect_all_imports(statements, "");
    if imports
        .iter()
        .any(|edge| matches!(edge.bind.as_str(), "int" | "type" | "*"))
        || ["int", "type"].into_iter().map(Name::from).any(|name| {
            declared.contains(&name)
                || writes.contains(&name)
                || vars.contains_key(&name)
                || globals.names.contains_key(&name)
                || globals.dynamic_names.contains(&name)
        })
    {
        return;
    }
    for statement in statements {
        if let ast::Stmt::ClassDef(class) = statement
            && class.decorator_list.is_empty()
            && class.type_params.is_none()
            && let Some(bases) = &class.arguments
            && bases.keywords.is_empty()
            && matches!(&*bases.args, [ast::Expr::Name(n)] if n.id.as_str() == "int")
            && passive(&class.body)
        {
            globals.int_subclass.insert(class.range);
        }
    }
}

// 只限制布局及定义阶段效果；普通方法和 __reduce__ 由原有管线生成，不解释方法正文。
fn passive(mut body: &[ast::Stmt]) -> bool {
    if let Some(ast::Stmt::Expr(e)) = body.first()
        && matches!(&*e.value, ast::Expr::StringLiteral(_))
    {
        body = &body[1..];
    }
    let mut names = FxHashSet::default();
    body.iter().all(|stmt| match stmt {
        ast::Stmt::Pass(_) => true,
        ast::Stmt::FunctionDef(f) => {
            let name = f.name.as_str();
            let plain = !name.starts_with("__") && name != "type";
            (plain || matches!(name, "__reduce__" | "__new__"))
                && names.insert(name)
                && !f.is_async
                && f.type_params.is_none()
                && f.decorator_list.is_empty()
                && f.returns.is_none()
                && f.parameters.iter().all(|arg| arg.annotation().is_none())
                && f.parameters
                    .args
                    .iter()
                    .all(|arg| arg.default.as_deref().is_none_or(safe_default))
                && f.parameters.kwonlyargs.is_empty()
                && f.parameters.posonlyargs.is_empty()
                && f.parameters.kwarg.is_none()
                && f.parameters.vararg.is_none()
        }
        _ => false,
    })
}

fn safe_default(expr: &ast::Expr) -> bool {
    match expr {
        ast::Expr::Call(call) => {
            matches!(&*call.func, ast::Expr::Name(n) if n.id.as_str() == "type")
                && call.arguments.keywords.is_empty()
                && matches!(&*call.arguments.args, [ast::Expr::NoneLiteral(_)])
        }
        ast::Expr::Tuple(t) => t.elts.is_empty(),
        ast::Expr::NoneLiteral(_) | ast::Expr::BooleanLiteral(_) | ast::Expr::StringLiteral(_) => {
            true
        }
        _ => false,
    }
}
