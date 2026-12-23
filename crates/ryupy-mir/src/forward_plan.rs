//! 静态转发试验。只取 HIR 上可证明按原序投影本地参数的直接全局调用。
//! 旧函数只读已编译代码；没有词法证明的任意字符串、生成器和闭包都不能换入。
use ryupy_hir::{CallArg, ExprKind, Function, FunctionKind, ParamKind, StmtKind};

/// 只对嵌套无闭包普通 def 签发，因其调用必须经过实际 PyFunction。
/// 1 = 可恢复的引导包装，2 = 直接转发；0 = 不支持。
pub(crate) fn recognize(hir: &ryupy_hir::Module, f: &Function) -> u8 {
    if hir.info.instance_globals
        || hir.info.foreign_class_construction
        || hir.info.stock_thin_functions
        || hir.info.introspection_profile
        || f.kind != FunctionKind::Nested
        || f.is_comprehension
        || f.is_generator
        || f.is_coroutine
        || f.closure.class_cell.is_some()
        || !f.closure.cells.is_empty()
        || f.closure.has_nested
        || !f.closure.free.is_empty()
        || f.params.is_empty()
    {
        return 0;
    }
    let params = &f.params;
    if params.last().unwrap().kind != ParamKind::VarKeyword {
        return 0;
    }
    if let [args, kw, rest] = params.as_slice()
        && args.kind == ParamKind::VarPositional
        && kw.kind == ParamKind::KeywordOnly
        && rest.kind == ParamKind::VarKeyword
    {
        return 1;
    }
    let body = &f.body;
    let [statement] = body.root.as_slice() else {
        return 0;
    };
    let StmtKind::Return(Some(expr)) = body.stmts[*statement].kind else {
        return 0;
    };
    let ExprKind::Call { callee, args } = &body.exprs[expr].kind else {
        return 0;
    };
    if !matches!(body.exprs[*callee].kind, ExprKind::ModuleVar(_))
        || args.len() != params.len()
        || params[0].kind != ParamKind::PositionalOrKeyword
        || !params.iter().any(|p| p.kind == ParamKind::KeywordOnly)
    {
        return 0;
    }
    for (param, arg) in params.iter().zip(args) {
        if param.default.is_some()
            || !matches!(body.exprs[arg.expr()].kind,ExprKind::Local(id) if id==param.local)
        {
            return 0;
        }
        match (param.kind, arg) {
            (ParamKind::PositionalOrKeyword, CallArg::Positional(_))
            | (ParamKind::VarKeyword, CallArg::DoubleStarred(_)) => {}
            (ParamKind::KeywordOnly, CallArg::Keyword(name, _))
                if *name == body.locals[param.local].name => {}
            _ => return 0,
        }
    }
    2
}
