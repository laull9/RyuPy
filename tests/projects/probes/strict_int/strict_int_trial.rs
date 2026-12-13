//! 隔离实验：只登记直属、单一真实内建候选及透明二元归约方法。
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
    if globals.instance_globals || globals.provider_namespace || globals.foreign_class_construction {
        return;
    }
    let (writes, _) = crate::exception_imports::binding_writes(statements);
    let imports = crate::imports::collect_all_imports(statements, "");
    if imports.iter().any(|edge| matches!(edge.bind.as_str(), "int" | "type" | "*"))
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
            globals.strict_int_trial.insert(class.range);
        }
    }
}

fn passive(mut body: &[ast::Stmt]) -> bool {
    if let Some(ast::Stmt::Expr(e)) = body.first()
        && matches!(&*e.value, ast::Expr::StringLiteral(_))
    {
        body = &body[1..];
    }
    let [ast::Stmt::FunctionDef(f)] = body else {
        return matches!(body, [] | [ast::Stmt::Pass(_)]);
    };
    let p = &f.parameters;
    if f.name.as_str() != "__reduce__"
        || f.is_async
        || f.type_params.is_some()
        || !f.decorator_list.is_empty()
        || f.returns.is_some()
        || !p.posonlyargs.is_empty()
        || !p.kwonlyargs.is_empty()
        || p.vararg.is_some()
        || p.kwarg.is_some()
        || p.iter().any(|arg| arg.annotation().is_some())
    {
        return false;
    }
    let [receiver, factory, operands] = p.args.as_slice() else {
        return false;
    };
    let Some(ast::Expr::Call(call)) = factory.default.as_deref() else {
        return false;
    };
    let [ast::Stmt::Return(ret)] = f.body.as_slice() else {
        return false;
    };
    let Some(ast::Expr::Tuple(result)) = ret.value.as_deref() else {
        return false;
    };
    receiver.default.is_none()
        && matches!(&*call.func, ast::Expr::Name(n) if n.id.as_str() == "type")
        && call.arguments.keywords.is_empty()
        && matches!(&*call.arguments.args, [ast::Expr::NoneLiteral(_)])
        && matches!(operands.default.as_deref(), Some(ast::Expr::Tuple(t)) if t.elts.is_empty())
        && matches!(&*result.elts, [ast::Expr::Name(a), ast::Expr::Name(b)]
            if a.id.as_str() == factory.parameter.name.as_str()
                && b.id.as_str() == operands.parameter.name.as_str())
}
