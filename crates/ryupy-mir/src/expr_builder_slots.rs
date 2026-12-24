//! 表达式构建的基本块写入与临时局部分配。
use crate::expr_builder::ExprBuilder;
use crate::mir::{LocalDecl, LocalId as MirLocalId, MirType, Statement};

impl ExprBuilder<'_> {
    pub fn push_stmt(&mut self, stmt: Statement) {
        self.blocks[*self.current_bb].stmts.push(stmt);
    }

    pub fn alloc_temp(&mut self, ty: MirType) -> MirLocalId {
        self.locals.alloc(LocalDecl {
            ty,
            name: None,
            is_cell: false,
        })
    }
}
