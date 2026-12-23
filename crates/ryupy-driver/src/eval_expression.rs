//! 真实单表达式已由 parser 和普通 HIR 验证。只在类型/MIR 前插入私有结果 ABI。
use crate::exec_units::NotStaged;
use ryupy_hir::{Builtin, CallArg, Expr, ExprKind, FunctionKind, Module, StmtKind};
pub(crate) fn mark_result(h: &mut Module) -> Result<(), NotStaged> {
    let mut entries = h
        .functions
        .iter_mut()
        .filter(|(_, f)| f.kind == FunctionKind::ModuleMain);
    let (_, f) = entries.next().ok_or(NotStaged::UnsupportedConstant)?;
    if entries.next().is_some() {
        return Err(NotStaged::UnsupportedConstant);
    }
    let [root] = f.body.root.as_slice() else {
        return Err(NotStaged::UnsupportedConstant);
    };
    let StmtKind::Expr(value) = f.body.stmts[*root].kind else {
        return Err(NotStaged::UnsupportedConstant);
    };
    let range = f.body.exprs[value].range;
    let callee = f.body.exprs.alloc(Expr {
        kind: ExprKind::Builtin(Builtin::Dynamic("@eval-result")),
        range,
    });
    let call = f.body.exprs.alloc(Expr {
        kind: ExprKind::Call {
            callee,
            args: vec![CallArg::Positional(value)],
        },
        range,
    });
    f.body.stmts[*root].kind = StmtKind::Expr(call);
    Ok(())
}
