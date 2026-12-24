//! 普通直调的纯绑定形状：只依赖实际HIR函数和实参，不求值或授权执行。
use crate::{CallArg, Function, ParamKind};

/// 一个实参在绑定计划中的去向。
#[derive(Clone, Copy, Debug)]
pub enum ArgSlot {
    /// 绑定到某个形参（具体下标记录在 `BindPlan::assigned`）。
    Param,
    /// 多出来的位置实参，进 `*args`。
    ExtraPositional,
    /// 多出来的关键字实参，进 `**kwargs`。
    ExtraKeyword,
}

/// 编译期绑定计划：每个实参去哪个形参，以及每个形参由哪个实参提供。
pub struct BindPlan {
    pub slots: Vec<ArgSlot>,
    /// 形参下标 → 提供它的实参下标。
    pub assigned: Vec<Option<usize>>,
}

/// 纯编译期绑定：只读 HIR 元数据，不求值任何表达式。
///
/// 返回 `None` 表示这组实参无法按 Python 规则绑定（过多 / 缺少 / 重复 / 未知关键字，
/// 或位置-only 参数被按关键字传入），调用方应改走运行时 binder。
pub fn plan_binding(func: &Function, args: &[CallArg]) -> Option<BindPlan> {
    let params = &func.params;
    let positional_slots: Vec<usize> = params
        .iter()
        .enumerate()
        .filter(|(_, param)| {
            matches!(
                param.kind,
                ParamKind::PositionalOnly | ParamKind::PositionalOrKeyword
            )
        })
        .map(|(index, _)| index)
        .collect();
    let var_positional = params
        .iter()
        .position(|param| param.kind == ParamKind::VarPositional);
    let var_keyword = params
        .iter()
        .position(|param| param.kind == ParamKind::VarKeyword);

    let mut assigned: Vec<Option<usize>> = vec![None; params.len()];
    let mut slots = Vec::with_capacity(args.len());
    let mut position = 0usize;

    for (arg_index, arg) in args.iter().enumerate() {
        match arg {
            CallArg::Positional(_) => {
                if position < positional_slots.len() {
                    let param_index = positional_slots[position];
                    if assigned[param_index].is_some() {
                        return None;
                    }
                    assigned[param_index] = Some(arg_index);
                    slots.push(ArgSlot::Param);
                    position += 1;
                } else if var_positional.is_some() {
                    slots.push(ArgSlot::ExtraPositional);
                } else {
                    return None;
                }
            }
            CallArg::Keyword(name, _) => {
                let matched = params.iter().position(|param| {
                    matches!(
                        param.kind,
                        ParamKind::PositionalOrKeyword | ParamKind::KeywordOnly
                    ) && func.body.locals[param.local].name.as_str() == name.as_str()
                });
                if let Some(param_index) = matched {
                    if assigned[param_index].is_some() {
                        return None;
                    }
                    assigned[param_index] = Some(arg_index);
                    slots.push(ArgSlot::Param);
                } else if var_keyword.is_some() {
                    slots.push(ArgSlot::ExtraKeyword);
                } else {
                    return None;
                }
            }
            CallArg::Starred(_) | CallArg::DoubleStarred(_) => return None,
        }
    }

    // 省略参数由当前函数对象绑定：默认tuple/dict可经任意别名修改或删除，
    // 定义期的默认值不能证明本次调用仍有默认值。完整实参继续保留直调。
    for (index, param) in params.iter().enumerate() {
        let is_variadic = matches!(param.kind, ParamKind::VarPositional | ParamKind::VarKeyword);
        if !is_variadic && assigned[index].is_none() {
            return None;
        }
    }

    Some(BindPlan { slots, assigned })
}

/// 在类型推导前枚举实际解析、完整普通调用的候选目标；这是风险相交条件，不是直调收据。
pub fn ordinary_direct_targets(
    module: &crate::Module,
) -> std::collections::BTreeSet<crate::FuncId> {
    use crate::{ExprKind, StmtKind};
    let mut names = std::collections::BTreeMap::<&str, usize>::new();
    let mut definitions = std::collections::BTreeMap::<crate::FuncId, usize>::new();
    for id in &module.top_functions {
        *names
            .entry(module.functions[*id].name.as_str())
            .or_default() += 1;
    }
    let variables: std::collections::BTreeSet<_> =
        module.vars.iter().map(|(_, v)| v.name.as_str()).collect();
    let main = &module.functions[module.main];
    for stmt in &main.body.root {
        if let StmtKind::FunctionDefaults(id) = &main.body.stmts[*stmt].kind {
            *definitions.entry(*id).or_default() += 1;
        }
    }
    let candidates: std::collections::BTreeSet<_> = module
        .top_functions
        .iter()
        .copied()
        .filter(|id| {
            let f = &module.functions[*id];
            let name = f.name.as_str();
            eligible_direct_caller(f)
                && !name.starts_with("__")
                && !variables.contains(name)
                && names.get(name) == Some(&1)
                && definitions.get(id) == Some(&1)
        })
        .collect();
    let mut called = std::collections::BTreeSet::new();
    for (_, caller) in module
        .functions
        .iter()
        .filter(|(_, f)| eligible_direct_caller(f))
    {
        for (_, expr) in caller.body.exprs.iter() {
            if let ExprKind::Call { callee, args } = &expr.kind
                && let ExprKind::Func(target) = &caller.body.exprs[*callee].kind
                && candidates.contains(target)
                && plan_binding(&module.functions[*target], args).is_some()
            {
                called.insert(*target);
            }
        }
    }
    called
}

/// 与实际未守卫/公共受证直调收据共用普通caller边界。
pub fn eligible_direct_caller(f: &Function) -> bool {
    f.kind == crate::FunctionKind::User
        && !f.is_generator
        && !f.is_coroutine
        && f.closure.free.is_empty()
}
