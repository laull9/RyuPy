//! i64 计数循环的步进边界。只有超出计数器范围的下一项会转为正常耗尽，
//! 其余整数运算仍由原本的溢出检查保护。

use crate::build::FunctionBuilder;
use crate::mir::{
    BinOp, BlockId, Constant, LocalId, MirType, Operand, Rvalue, Statement, Terminator,
};

pub(crate) enum CountedRangeStep {
    Unguarded,
    Fixed {
        overflow: BinOp,
        limit: i64,
    },
    Variable {
        positive: LocalId,
        limit: LocalId,
    },
}

impl FunctionBuilder<'_> {
    pub(crate) fn prepare_counted_range_step(
        &mut self,
        operand: &Operand,
        stride: LocalId,
    ) -> CountedRangeStep {
        if let Operand::Const(Constant::I64(s)) = operand {
            let s = *s;
            // 进入循环体时，单位步长的 counter 与 stop 至少相差 1，
            // 因此这一步加法必定可表示。常量 0 则由调用方的诊断处理。
            return match s {
                -1..=1 => CountedRangeStep::Unguarded,
                2.. => CountedRangeStep::Fixed {
                    overflow: BinOp::Gt,
                    limit: i64::MAX - s,
                },
                _ => CountedRangeStep::Fixed {
                    overflow: BinOp::Lt,
                    limit: i64::MIN - s,
                },
            };
        }

        // 只在对应的方向计算一次边界；MIN - MIN 可以表示，不必计算 -MIN。
        let positive = self.alloc_temp(MirType::Bool);
        let limit = self.alloc_temp(MirType::I64);
        self.push_stmt(Statement::Assign {
            dest: positive,
            value: Rvalue::Binary {
                op: BinOp::Gt,
                lhs: Operand::Local(stride),
                rhs: Operand::Const(Constant::I64(0)),
            },
        });
        let up = self.new_block();
        let down = self.new_block();
        let ready = self.new_block();
        self.terminate_current(Terminator::Branch {
            cond: Operand::Local(positive),
            then_: up,
            else_: down,
        });
        for (block, bound) in [(up, i64::MAX), (down, i64::MIN)] {
            self.current_bb = block;
            self.push_stmt(Statement::Assign {
                dest: limit,
                value: Rvalue::Binary {
                    op: BinOp::Sub,
                    lhs: Operand::Const(Constant::I64(bound)),
                    rhs: Operand::Local(stride),
                },
            });
            self.terminate_current(Terminator::Goto(ready));
        }
        self.current_bb = ready;
        CountedRangeStep::Variable { positive, limit }
    }

    pub(crate) fn emit_counted_range_step(
        &mut self,
        guard: CountedRangeStep,
        counter: LocalId,
        stride: LocalId,
        condition: BlockId,
        exhausted: BlockId,
    ) {
        // 下一项若超出 i64，则必定已经越过同方向的排他终点。走 else，
        // 而不是 break，也不改变局部循环变量最后一次被赋予的值。
        match guard {
            CountedRangeStep::Unguarded => {}
            CountedRangeStep::Fixed { overflow, limit } => {
                let add = self.new_block();
                self.branch_counted_range_overflow(
                    overflow,
                    counter,
                    Operand::Const(Constant::I64(limit)),
                    exhausted,
                    add,
                );
                self.current_bb = add;
            }
            CountedRangeStep::Variable { positive, limit } => {
                let up = self.new_block();
                let down = self.new_block();
                let add = self.new_block();
                self.terminate_current(Terminator::Branch {
                    cond: Operand::Local(positive),
                    then_: up,
                    else_: down,
                });
                for (block, op) in [(up, BinOp::Gt), (down, BinOp::Lt)] {
                    self.current_bb = block;
                    self.branch_counted_range_overflow(
                        op,
                        counter,
                        Operand::Local(limit),
                        exhausted,
                        add,
                    );
                }
                self.current_bb = add;
            }
        }
        self.push_stmt(Statement::Assign {
            dest: counter,
            value: Rvalue::Binary {
                op: BinOp::Add,
                lhs: Operand::Local(counter),
                rhs: Operand::Local(stride),
            },
        });
        self.terminate_current(Terminator::Goto(condition));
    }

    fn branch_counted_range_overflow(
        &mut self,
        op: BinOp,
        counter: LocalId,
        limit: Operand,
        exhausted: BlockId,
        add: BlockId,
    ) {
        let overflow = self.alloc_temp(MirType::Bool);
        self.push_stmt(Statement::Assign {
            dest: overflow,
            value: Rvalue::Binary {
                op,
                lhs: Operand::Local(counter),
                rhs: limit,
            },
        });
        self.terminate_current(Terminator::Branch {
            cond: Operand::Local(overflow),
            then_: exhausted,
            else_: add,
        });
    }
}
