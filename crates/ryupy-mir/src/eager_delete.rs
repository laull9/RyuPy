//! 保留 HIR 的合成推导函数和共享 cell，仅区分删除后空槽属于本帧还是外层帧。
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_hir::{ExprKind, FuncId, Module, StmtKind};

pub(crate) fn slots(hir: &Module) -> FxHashMap<FuncId, Vec<usize>> {
    let mut slots: FxHashMap<FuncId, Vec<usize>> = FxHashMap::default();
    // 闭包分析先登记父函数再登记其嵌套函数。沿实际 Lambda 创建边传播，
    // 不按同名、文本范围或推导深度猜 owner。真正的函数、lambda、生成器都切断传播。
    for (id, owner) in hir.functions.iter() {
        let mut deleted = FxHashSet::default();
        for &local in &owner.body.eager_named_cells {
            deleted.insert(&owner.body.locals[local].name);
        }
        if !owner.closure.cells.is_empty() {
            for (_, stmt) in owner.body.stmts.iter() {
                if let StmtKind::Delete(targets) = &stmt.kind {
                    for target in targets {
                        if let ExprKind::Local(local) = owner.body.exprs[*target].kind {
                            let name = &owner.body.locals[local].name;
                            if owner.closure.cells.contains(name) {
                                deleted.insert(name);
                            }
                        }
                    }
                }
            }
        }
        let inherited = slots.get(&id).cloned().unwrap_or_default();
        if deleted.is_empty() && inherited.is_empty() {
            continue;
        }
        for (_, expr) in owner.body.exprs.iter() {
            let ExprKind::Lambda(child) = expr.kind else {
                continue;
            };
            let function = &hir.functions[child];
            if !function.is_comprehension || function.is_generator {
                continue;
            }
            for (index, name) in function.closure.free.iter().enumerate() {
                if deleted.contains(name)
                    || inherited.iter().any(|&i| &owner.closure.free[i] == name)
                {
                    slots.entry(child).or_default().push(index);
                }
            }
        }
    }
    slots
}
