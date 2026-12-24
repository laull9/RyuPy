//! 新的普通词法直接globals只读后置证明；不授予公开cell或类域签发能力。
use crate::{GlobalStorage, InstanceStateSource, Program, Rvalue, Statement, source_provenance};

pub fn require_nested_direct_owner(program: &Program) -> Result<(), Vec<String>> {
    source_provenance::require_program(program)?;
    let Some(source) = source_provenance::for_function(&program.globals, program.entry) else {
        return Err(vec!["嵌套环境缺少实际源码所属".into()]);
    };
    if !matches!(
        &program.globals[source].storage,
        GlobalStorage::CodeSource { entry, legacy_entry: None, .. } if *entry == program.entry
    ) || program.functions[program.entry].module_state_source
        != Some(InstanceStateSource::ModuleEntryParameter)
    {
        return Err(vec!["嵌套环境没有真实实例入口".into()]);
    }
    let mut errors = Vec::new();
    let mut nested = false;
    for (caller_id, caller) in program.functions.iter() {
        for (_, block) in caller.body.blocks.iter() {
            for stmt in &block.stmts {
                let (Statement::Assign { value, .. } | Statement::Eval(value)) = stmt else {
                    continue;
                };
                let Rvalue::MakeFunction {
                    func,
                    instance_context,
                    ..
                } = value
                else {
                    continue;
                };
                let target = &program.functions[*func];
                // 通用validate已核context支配、实际隐藏参数次序、签名、默认值及Env实参。
                // 此处再冻结本unit实际工厂及定义来源，拒绝由另一单元借owner。
                if instance_context.is_none()
                    || source_provenance::for_function(&program.globals, caller_id) != Some(source)
                    || source_provenance::for_function(&program.globals, *func) != Some(source)
                    || target.module_state_source != Some(InstanceStateSource::FunctionParameter)
                    || target
                        .definition
                        .as_ref()
                        .is_none_or(|d| d.closure_names.is_some())
                {
                    errors.push("嵌套环境工厂缺少同源真实普通实例定义".into());
                    continue;
                }
                if caller_id != program.entry
                    && caller.module_state_source == Some(InstanceStateSource::FunctionParameter)
                {
                    nested = true;
                }
            }
        }
    }
    if !nested {
        errors.push("嵌套环境缺少实际函数内的实例工厂".into());
    }
    errors.is_empty().then_some(()).ok_or(errors)
}

/// 额外要求显式普通嵌套图的每一个实际工厂都携带独立公开cell签名布局。
/// 通用校验仍负责真实hidden State/Env、来源、签名与每个MakeFunction实参。
pub fn require_nested_public_owner(program: &Program) -> Result<(), Vec<String>> {
    require_nested_direct_owner(program)?;
    let mut errors = Vec::new();
    for (_, caller) in program.functions.iter() {
        for (_, block) in caller.body.blocks.iter() {
            for stmt in &block.stmts {
                if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt
                    && let Rvalue::MakeFunction { func, .. } = value
                {
                    let target = &program.functions[*func];
                    if !target.instance_capabilities.owned_closure_reflection
                        || target
                            .definition
                            .as_ref()
                            .is_none_or(|definition| definition.owned_closure_names.is_none())
                    {
                        errors.push("显式嵌套环境工厂缺少真实公开cell签名".into());
                    }
                }
            }
        }
    }
    errors.is_empty().then_some(()).ok_or(errors)
}
