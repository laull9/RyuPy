//! 独立 opt-in 的有限生成来源抽象事实。只分析已解析FuncId及有限不可变输入、私有容器数据流；
//! 不执行用户函数、描述符或生成器前缀副作用。Unknown保持普通调用，不因字符串内容获得许可。
use rustc_hash::FxHashMap;
use ryupy_hir::{
    AssignTarget, BinOp, Binding, Body, CallArg, ExprId, ExprKind, FStringPart, FuncId,
    FunctionKind, Literal, LocalId, Module, ParamKind, StmtId, StmtKind,
};

const MAX_SOURCE: usize = 16_384;
const MAX_ITEMS: usize = 32;
const MAX_DEPTH: u8 = 24;

pub(crate) struct Proof {
    pub(crate) function: FuncId,
    pub(crate) arguments: Vec<CallArg>,
    pub(crate) text: String,
}

#[derive(Clone, Debug)]
enum Value {
    Text(String),
    Int(i64),
    Tuple(Vec<Value>),
    // 只允许直接局部槽持有；禁止将它作为普通值复制/传递，避免把可变别名误证为独立列表。
    FreshList(Vec<String>),
}
impl Value {
    fn immutable(&self) -> bool {
        match self {
            Self::FreshList(_) => false,
            Self::Tuple(items) => items.iter().all(Self::immutable),
            _ => true,
        }
    }

    fn into_text(self) -> Option<String> {
        match self {
            Self::Text(text) => Some(text),
            _ => None,
        }
    }
}

struct Budget {
    steps: usize,
    bytes: usize,
}
impl Budget {
    fn new() -> Self {
        Self {
            steps: 512,
            bytes: 131_072,
        }
    }
    fn step(&mut self) -> Option<()> {
        self.steps = self.steps.checked_sub(1)?;
        Some(())
    }
    fn text(&mut self, value: String) -> Option<Value> {
        if value.len() > MAX_SOURCE || !value.is_ascii() || value.contains(['\r', '\0']) {
            return None;
        }
        self.bytes = self.bytes.checked_sub(value.len())?;
        Some(Value::Text(value))
    }
}

// 调用处仅直接精确字面量有限元组。禁止隐式读取locals、用户转换或可变参数。
fn constant(body: &Body, id: ExprId, budget: &mut Budget, depth: u8) -> Option<Value> {
    if depth > MAX_DEPTH {
        return None;
    }
    budget.step()?;
    match &body.exprs[id].kind {
        ExprKind::Literal(Literal::Str(value)) => budget.text(value.to_string()),
        ExprKind::Literal(Literal::Int(value)) => Some(Value::Int(i64::try_from(*value).ok()?)),
        ExprKind::Tuple(items) if items.len() <= MAX_ITEMS => Some(Value::Tuple(
            items
                .iter()
                .map(|id| constant(body, *id, budget, depth + 1))
                .collect::<Option<_>>()?,
        )),
        _ => None,
    }
}

pub(crate) fn prove(module: &Module, caller: FuncId, source: ExprId) -> Option<Proof> {
    if module.info.name != "__main__"
        || module.info.instance_globals
        || module.info.stock_thin_functions
        || module.info.foreign_class_construction
        || module.info.instance_capabilities.provider_namespace
    {
        return None;
    }
    let caller = &module.functions[caller].body;
    let ExprKind::Call { callee, args } = &caller.exprs[source].kind else {
        return None;
    };
    let ExprKind::Func(function) = caller.exprs[*callee].kind else {
        return None;
    };
    let generator = &module.functions[function];
    if generator.kind != FunctionKind::User
        || !module.top_functions.contains(&function)
        || generator.is_generator
        || generator.is_coroutine
        || generator.is_async_generator
        || !generator.closure.free.is_empty()
        || !generator.closure.cells.is_empty()
        || generator.closure.has_nested
        || generator.params.len() != args.len()
        || args.len() > MAX_ITEMS
    {
        return None;
    }
    let mut analysis = Analysis {
        body: &generator.body,
        facts: FxHashMap::default(),
        budget: Budget::new(),
        started: false,
    };
    for (param, arg) in generator.params.iter().zip(args) {
        let CallArg::Positional(id) = arg else {
            return None;
        };
        if param.default.is_some()
            || !matches!(
                param.kind,
                ParamKind::PositionalOnly | ParamKind::PositionalOrKeyword
            )
        {
            return None;
        }
        let v = constant(caller, *id, &mut analysis.budget, 0)?;
        analysis.facts.insert(param.local, v);
    }
    // 首切只允许单一末尾return；循环内return或其他未知控制流拒绝。
    let (last, prefix) = generator.body.root.split_last()?;
    for stmt in prefix {
        analysis.statement(*stmt)?;
    }
    let StmtKind::Return(Some(result)) = generator.body.stmts[*last].kind else {
        return None;
    };
    let text = analysis.eval(result, 0)?.into_text()?;
    Some(Proof {
        function,
        arguments: args.clone(),
        text,
    })
}

struct Analysis<'a> {
    body: &'a Body,
    facts: FxHashMap<LocalId, Value>,
    budget: Budget,
    started: bool,
}
impl Analysis<'_> {
    fn statement(&mut self, id: StmtId) -> Option<()> {
        self.budget.step()?;
        let body = self.body;
        match &body.stmts[id].kind {
            StmtKind::Pass => Some(()),
            StmtKind::Assign {
                target: AssignTarget::Local(local),
                value,
            } => {
                self.started = true;
                let value = self.eval(*value, 0)?;
                self.facts.insert(*local, value);
                Some(())
            }
            StmtKind::ForEach {
                var: Binding::Local(local),
                iter,
                body: statements,
                orelse,
            } if orelse.is_empty() => {
                self.started = true;
                let Value::Tuple(items) = self.eval(*iter, 0)? else {
                    return None;
                };
                if items.len() > MAX_ITEMS {
                    return None;
                }
                for item in items {
                    self.budget.step()?;
                    self.facts.insert(*local, item);
                    for nested in statements {
                        self.statement(*nested)?;
                    }
                }
                Some(())
            }
            StmtKind::Expr(expr) => {
                let ExprKind::Call { callee, args } = &body.exprs[*expr].kind else {
                    return None;
                };
                if let ExprKind::Attribute { base, name } = &body.exprs[*callee].kind
                    && name.as_str() == "append"
                    && let ExprKind::Local(local) = body.exprs[*base].kind
                {
                    let [CallArg::Positional(item)] = args.as_slice() else {
                        return None;
                    };
                    let text = self.eval(*item, 0)?.into_text()?;
                    let Some(Value::FreshList(items)) = self.facts.get_mut(&local) else {
                        return None;
                    };
                    if items.len() >= MAX_ITEMS {
                        return None;
                    }
                    items.push(text);
                    return Some(());
                }
                // 源容器创建前的作用隔离边界：仅普通用户调用/模块对象方法、精确不可变实参。
                // 完全不求值callee或结果；运行期仍执行原调用，失败就不产生source。
                // 严格无cell/provider/动态局部帧修改域，后续源值不依赖这些外部状态。
                if self.started {
                    return None;
                }
                self.prefix_effect(*callee, args)
            }
            _ => None,
        }
    }

    fn prefix_effect(&mut self, callee: ExprId, args: &[CallArg]) -> Option<()> {
        let body = self.body;
        let target = match &body.exprs[callee].kind {
            ExprKind::Func(_) => true,
            ExprKind::Attribute { base, .. } => {
                matches!(body.exprs[*base].kind, ExprKind::ModuleVar(_))
            }
            _ => false,
        };
        if !target || args.len() > MAX_ITEMS {
            return None;
        }
        for arg in args {
            let CallArg::Positional(id) = arg else {
                return None;
            };
            if !self.eval(*id, 0)?.immutable() {
                return None;
            }
        }
        Some(())
    }

    fn eval(&mut self, id: ExprId, depth: u8) -> Option<Value> {
        if depth > MAX_DEPTH {
            return None;
        }
        self.budget.step()?;
        let body = self.body;
        match &body.exprs[id].kind {
            ExprKind::Literal(Literal::Str(text)) => self.budget.text(text.to_string()),
            ExprKind::Literal(Literal::Int(value)) => Some(Value::Int(i64::try_from(*value).ok()?)),
            ExprKind::Local(local) => {
                let v = self.facts.get(local)?;
                v.immutable().then(|| v.clone())
            }
            ExprKind::Tuple(items) if items.len() <= MAX_ITEMS => {
                let mut facts = Vec::with_capacity(items.len());
                for item in items {
                    let fact = self.eval(*item, depth + 1)?;
                    if !fact.immutable() {
                        return None;
                    }
                    facts.push(fact);
                }
                Some(Value::Tuple(facts))
            }
            ExprKind::List(items) if items.len() <= MAX_ITEMS => Some(Value::FreshList(
                items
                    .iter()
                    .map(|id| self.eval(*id, depth + 1)?.into_text())
                    .collect::<Option<_>>()?,
            )),
            ExprKind::Binary {
                op: BinOp::Add,
                lhs,
                rhs,
                inplace: false,
            } => {
                let left = self.eval(*lhs, depth + 1)?.into_text()?;
                let right = self.eval(*rhs, depth + 1)?.into_text()?;
                if left.len().checked_add(right.len())? > MAX_SOURCE {
                    return None;
                }
                self.budget.text(left + &right)
            }
            ExprKind::FString(parts) if parts.len() <= MAX_ITEMS => {
                let mut text = String::new();
                for part in parts {
                    let value = match part {
                        FStringPart::Literal(value) => value.to_string(),
                        FStringPart::Value {
                            value,
                            conversion: 0,
                            spec: None,
                        } => match self.eval(*value, depth + 1)? {
                            Value::Text(t) => t,
                            Value::Int(n) => n.to_string(),
                            _ => return None,
                        },
                        _ => return None,
                    };
                    if text.len().checked_add(value.len())? > MAX_SOURCE {
                        return None;
                    }
                    text.push_str(&value);
                }
                self.budget.text(text)
            }
            ExprKind::Call { callee, args } => self.exact_join(*callee, args, depth + 1),
            _ => None,
        }
    }

    fn exact_join(&mut self, callee: ExprId, args: &[CallArg], depth: u8) -> Option<Value> {
        if depth > MAX_DEPTH {
            return None;
        }
        let body = self.body;
        let ExprKind::Attribute { base, name } = &body.exprs[callee].kind else {
            return None;
        };
        if name.as_str() != "join" {
            return None;
        }
        let [CallArg::Positional(arg)] = args else {
            return None;
        };
        let sep = self.eval(*base, depth)?.into_text()?;
        let values = if let ExprKind::Local(local) = body.exprs[*arg].kind
            && let Some(Value::FreshList(items)) = self.facts.get(&local)
        {
            items.clone()
        } else {
            let Value::Tuple(items) = self.eval(*arg, depth)? else {
                return None;
            };
            items
                .into_iter()
                .map(Value::into_text)
                .collect::<Option<Vec<_>>>()?
        };
        let size = values.iter().try_fold(
            sep.len().checked_mul(values.len().saturating_sub(1))?,
            |sum, v| sum.checked_add(v.len()),
        )?;
        if size > MAX_SOURCE {
            return None;
        }
        self.budget.text(values.join(&sep))
    }
}

#[cfg(test)]
#[path = "source_generator_proof_tests.rs"]
mod tests;
