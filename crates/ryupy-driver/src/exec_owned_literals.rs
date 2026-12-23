//! 独立 exec 正文的 LOAD_CONST 所有权。只标记普通编译器已经识别的不可变常量；
//! 运行期表达式与调用不共享结果，普通程序完全不经过此变换。
use crate::exec_units::NotStaged;
use ryupy_hir::{BinOp, Builtin, CallArg, Expr, ExprKind as E, Literal as L, Module, UnaryOp};
use std::collections::HashMap;

#[derive(Clone, Copy)]
enum Shape {
    Int(i128),
    Immutable,
    Other,
}
impl Shape {
    fn constant(self) -> bool {
        !matches!(self, Self::Other)
    }
}

pub(super) fn mark(mut hir: Module) -> Result<Module, NotStaged> {
    for (_, f) in hir.functions.iter_mut() {
        let body = &mut f.body.exprs;
        let original: Vec<_> = body.iter().map(|(i, e)| (i, e.clone())).collect();
        let mut shapes = HashMap::new();
        for (id, expr) in original {
            use Shape::*;
            let shape = |i: &_| shapes.get(i).copied().unwrap_or(Other);
            let (s, owned) = match &expr.kind {
                E::Literal(L::Int(v)) => (Int(*v), !(-5..=256).contains(v)),
                E::Literal(L::Float(_)) => (Immutable, true),
                E::Literal(L::Str(text)) => {
                    let shared = text.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
                        || (text.chars().count() == 1
                            && text.chars().next().is_some_and(|c| c as u32 <= 255));
                    (Immutable, !shared)
                }
                E::Literal(L::None | L::Bool(_)) => (Immutable, false),
                E::Literal(L::Unicode(_) | L::BigInt(_)) | E::Bytes(_) => {
                    return Err(NotStaged::UnsupportedConstant);
                }
                E::Tuple(items) if items.iter().all(|i| shape(i).constant()) => {
                    if items.is_empty() {
                        return Err(NotStaged::UnsupportedConstant);
                    }
                    (Immutable, true)
                }
                E::Unary { op, operand } if shape(operand).constant() => {
                    match (op, shape(operand)) {
                        (UnaryOp::Neg, Int(n)) => (Int(-n), !(-5..=256).contains(&-n)),
                        (UnaryOp::Pos, Int(n)) => (Int(n), !(-5..=256).contains(&n)),
                        (UnaryOp::Not, _) => (Immutable, false),
                        _ => return Err(NotStaged::UnsupportedConstant),
                    }
                }
                E::Binary {
                    op,
                    lhs,
                    rhs,
                    inplace: false,
                } if shape(lhs).constant() && shape(rhs).constant() => {
                    let (Int(a), Int(b)) = (shape(lhs), shape(rhs)) else {
                        return Err(NotStaged::UnsupportedConstant);
                    };
                    let n = match op {
                        BinOp::Add => a.checked_add(b),
                        BinOp::Sub => a.checked_sub(b),
                        BinOp::Mul => a.checked_mul(b),
                        _ => None,
                    }
                    .filter(|n| i64::try_from(*n).is_ok())
                    .ok_or(NotStaged::UnsupportedConstant)?;
                    (Int(n), !(-5..=256).contains(&n))
                }
                _ => (Other, false),
            };
            shapes.insert(id, s);
            if owned {
                let range = expr.range;
                let value = body.alloc(expr);
                let callee = body.alloc(Expr {
                    kind: E::Builtin(Builtin::Dynamic("@exec-owned-const")),
                    range,
                });
                body[id].kind = E::Call {
                    callee,
                    args: vec![CallArg::Positional(value)],
                };
            }
        }
    }
    Ok(hir)
}
