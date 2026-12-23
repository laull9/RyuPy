//! 语法操作符与类型标注到 HIR 的映射辅助。
//!
//! 职责：
//! 1. 将 Ruff AST 的各类运算操作符（算术、位运算、比较、一元、逻辑）转换为 HIR 的对应枚举；
//! 2. 将源码中的类型标注（如 `int`、`float`、`bool` 等）解析为 [`TypeRef`]；
//! 3. 无法证明的标注保留运行时语义，不据此增加参数类型限制。

use ryupy_base::{Diagnostic, FileId, Ranged};
use ryupy_syntax::ast;

use crate::hir::{BinOp, BoolOp, CmpOp, Expr, ExprKind, Name, TypeRef, UnaryOp};
use crate::scope::{GlobalScope, Resolution};

/// 映射二元算术与位运算符。
pub fn map_bin_op(op: ast::Operator) -> Option<BinOp> {
    Some(match op {
        ast::Operator::Add => BinOp::Add,
        ast::Operator::Sub => BinOp::Sub,
        ast::Operator::Mult => BinOp::Mul,
        ast::Operator::Div => BinOp::TrueDiv,
        ast::Operator::FloorDiv => BinOp::FloorDiv,
        ast::Operator::Mod => BinOp::Mod,
        ast::Operator::Pow => BinOp::Pow,
        ast::Operator::BitAnd => BinOp::BitAnd,
        ast::Operator::BitOr => BinOp::BitOr,
        ast::Operator::BitXor => BinOp::BitXor,
        ast::Operator::LShift => BinOp::LShift,
        ast::Operator::RShift => BinOp::RShift,
        ast::Operator::MatMult => BinOp::MatMul,
    })
}

/// 映射一元运算符。
pub fn map_unary_op(op: ast::UnaryOp) -> Option<UnaryOp> {
    Some(match op {
        ast::UnaryOp::Invert => UnaryOp::Invert,
        ast::UnaryOp::Not => UnaryOp::Not,
        ast::UnaryOp::UAdd => UnaryOp::Pos,
        ast::UnaryOp::USub => UnaryOp::Neg,
    })
}

/// 映射比较运算符。
pub fn map_cmp_op(op: ast::CmpOp) -> Option<CmpOp> {
    Some(match op {
        ast::CmpOp::Eq => CmpOp::Eq,
        ast::CmpOp::NotEq => CmpOp::NotEq,
        ast::CmpOp::Lt => CmpOp::Lt,
        ast::CmpOp::LtE => CmpOp::LtE,
        ast::CmpOp::Gt => CmpOp::Gt,
        ast::CmpOp::GtE => CmpOp::GtE,
        ast::CmpOp::In => CmpOp::In,
        ast::CmpOp::NotIn => CmpOp::NotIn,
        ast::CmpOp::Is => CmpOp::Is,
        ast::CmpOp::IsNot => CmpOp::IsNot,
    })
}

/// 映射短路布尔运算符。
pub fn map_bool_op(op: ast::BoolOp) -> BoolOp {
    match op {
        ast::BoolOp::And => BoolOp::And,
        ast::BoolOp::Or => BoolOp::Or,
    }
}

/// 将 AST 类型标注表达式降级为 HIR [`TypeRef`]。
pub fn lower_type_ref(
    expr: &ast::Expr,
    _file: FileId,
    globals: &GlobalScope,
    _diags: &mut Vec<Diagnostic>,
) -> TypeRef {
    if globals.postponed_annotations {
        return TypeRef::Runtime;
    }
    match expr {
        ast::Expr::Name(name) => match name.id.as_str() {
            "int" => TypeRef::Int,
            "float" => TypeRef::Float,
            "bool" => TypeRef::Bool,
            "str" => TypeRef::Str,
            "None" => TypeRef::None,
            other => {
                if let Some(Resolution::Class(cls_id)) = globals.names.get(&Name::from(other)) {
                    TypeRef::Class(*cls_id)
                } else {
                    TypeRef::Runtime
                }
            }
        },
        ast::Expr::NoneLiteral(_) => TypeRef::None,
        _ => TypeRef::Runtime,
    }
}

impl crate::expr::ExprLowerCtx<'_> {
    pub(crate) fn lower_bool_op(&mut self, b: &ast::ExprBoolOp) -> ExprKind {
        let op = map_bool_op(b.op);
        if b.values.is_empty() {
            return ExprKind::Missing;
        }
        if b.values.len() == 1 {
            let single = self.lower_expr(&b.values[0]);
            return self.body.exprs[single].kind.clone();
        }

        // 多元布尔左结合展开：a and b and c => (a and b) and c
        let mut cur = self.lower_expr(&b.values[0]);
        for val_expr in &b.values[1..] {
            let rhs = self.lower_expr(val_expr);
            cur = self.body.exprs.alloc(Expr {
                kind: ExprKind::BoolOp { op, lhs: cur, rhs },
                range: b.range(),
            });
        }
        self.body.exprs[cur].kind.clone()
    }
}
