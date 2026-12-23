//! MIR 自有的函数定义来源；只携带纯数据，不把 HIR 或 AST 暴露给后端。
use rustc_hash::FxHashSet;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DefinitionInfo {
    pub lexical_qualname: String,
    pub firstlineno: u32,
    /// 静态嵌套函数转发证明；0 无权限。未经新编译器证明不构造运行时代码能力。
    pub forward_code: u8,
    /// 真实普通函数的 HIR 捕获顺序。None 不授予公开cell，Some空表是无闭包的证明。
    pub closure_names: Option<Vec<String>>,
    /// 已核真实普通实例定义的单独公开cell布局；空表也是证明。
    pub owned_closure_names: Option<Vec<String>>,
    /// 显式profile才携带；每个实际canonical def在构造后冷登记。
    pub introspection_kind: Option<PythonFunctionKind>,
}

/// HIR真实种类经过MIR保持，后端不按方法符号/委托/返回载体猜测。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(i64)]
pub enum PythonFunctionKind {
    OrdinaryModule = 0,
    Generator = 1,
    Coroutine = 2,
    AsyncGenerator = 3,
    OrdinaryNonModule = 4,
}

/// 一个共享签名只对应一个定义；内部恢复函数不允许借用用户函数来源。
pub(crate) fn validate(program: &crate::Program, errors: &mut Vec<String>) {
    let mut signatures = FxHashSet::default();
    for (_, function) in program.functions.iter() {
        if let Some(signature) = function.signature_global
            && !signatures.insert(signature)
        {
            errors.push(format!("函数 `{}` 的定义签名被重复使用", function.name));
        }
        if let Some(definition) = &function.definition {
            if function.signature_global.is_none()
                && function.module_state_source != Some(crate::InstanceStateSource::StockThinLease)
                && !matches!(function.core, crate::FunctionCore::GenericCompanion { .. })
            {
                errors.push(format!("函数 `{}` 的定义来源缺少共享签名", function.name));
            }
            if let Some(names) = &definition.closure_names {
                let unique: FxHashSet<_> = names.iter().collect();
                if unique.len() != names.len()
                    || names.iter().any(|n| n.is_empty())
                    || function.env.is_some() == names.is_empty()
                    || function.module_state.is_some()
                {
                    errors.push(format!(
                        "函数 `{}` 的公开闭包顺序与实际Env不匹配",
                        function.name
                    ));
                }
                // 对真实Env的每个读取都有唯一index和原始绑定名；不能让发布元数据与代码读取错位。
                if let Some(env) = function.env {
                    for (_, block) in function.body.blocks.iter() {
                        for statement in &block.stmts {
                            if let crate::Statement::Assign { value, .. }
                            | crate::Statement::Eval(value) = statement
                                && let crate::Rvalue::Call {
                                    callee: crate::Callee::Runtime(crate::RuntimeFn::CellGetFree),
                                    args,
                                } = value
                                && matches!(args.first(),Some(crate::Operand::Local(actual)) if *actual==env)
                            {
                                let same = matches!(args.as_slice(),[_,crate::Operand::Const(crate::Constant::I64(index)),crate::Operand::Const(crate::Constant::Str(name))]
                                    if usize::try_from(*index).ok().and_then(|i|names.get(i))==Some(name));
                                if !same {
                                    errors.push(format!(
                                        "函数 `{}` 的公开cell顺序与原始自由变量访问不匹配",
                                        function.name
                                    ));
                                }
                            }
                        }
                    }
                }
            }
            if definition.firstlineno == 0 {
                errors.push(format!("函数 `{}` 的定义来源不是有效源行号", function.name));
            }
        }
    }
    crate::owned_closure_contract::validate_program(program, errors);
}
