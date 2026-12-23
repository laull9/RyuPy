//! 源码字节位置与语句行号换算；独立于名字解析和模块编排。
use crate::hir::{ExprId, ExprKind, UnaryOp};
use crate::lower::StmtLowerCtx;

/// 预先算出每一行的起始字节偏移，供 `TextRange` → 行号换算。
pub(crate) fn line_starts(source: &str) -> Vec<usize> {
    let mut starts = vec![0usize];
    for (idx, byte) in source.bytes().enumerate() {
        if byte == b'\n' {
            starts.push(idx + 1);
        }
    }
    starts
}

impl StmtLowerCtx<'_> {
    /// 字节偏移 → 1 起行号。
    pub(crate) fn line_of(&self, offset: usize) -> u32 {
        match self.line_starts.binary_search(&offset) {
            Ok(idx) => idx as u32 + 1,
            Err(idx) => idx as u32,
        }
    }

    /// 短路只沿布尔树登记求值位置，不把外层调用的位置套到跨行实参或合成语句上。
    pub(crate) fn record_condition_lines(&mut self, root: ExprId, header: u32) {
        let end = self.body.exprs[root].range.end().to_usize();
        if self.line_of(end.saturating_sub(1)) <= header {
            return;
        }
        let mut stack = vec![root];
        while let Some(id) = stack.pop() {
            let expr = &self.body.exprs[id];
            match expr.kind {
                ExprKind::BoolOp { lhs, rhs, .. } => stack.extend([rhs, lhs]),
                ExprKind::Unary {
                    op: UnaryOp::Not,
                    operand,
                } => stack.push(operand),
                ExprKind::Call { .. }
                | ExprKind::Binary { .. }
                | ExprKind::Compare { .. }
                | ExprKind::Attribute { .. }
                | ExprKind::Subscript { .. } => {
                    let start = expr.range.start().to_usize();
                    let end = expr.range.end().to_usize();
                    let line = self.line_of(start);
                    if start < end && line > header && self.line_of(end - 1) == line {
                        self.body.condition_lines.insert(id, (line, header));
                    }
                }
                _ => {}
            }
        }
    }
}
