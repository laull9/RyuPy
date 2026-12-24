//! 只验证独立真实普通实例签名的公开cell布局；不改变旧Legacy校验、cell存储或调用。
use crate::{
    Callee, Constant, FnId, Function, FunctionCore, GlobalDecl, GlobalStorage, InstanceStateSource,
    LinkedProgram, ModuleExecutionKind, Operand, Program, RuntimeFn, Rvalue, Statement,
    source_provenance,
};
use la_arena::Arena;
use rustc_hash::FxHashSet;

fn names(function: &Function) -> Option<&[String]> {
    function.definition.as_ref()?.owned_closure_names.as_deref()
}

fn validate_definition(
    id: FnId,
    function: &Function,
    globals: &Arena<GlobalDecl>,
    errors: &mut Vec<String>,
) {
    let Some(definition) = &function.definition else {
        return;
    };
    let Some(names) = definition.owned_closure_names.as_deref() else {
        return;
    };
    let caps = function.instance_capabilities;
    let source = source_provenance::for_function(globals, id);
    if source.is_none_or(|g| {
        !matches!(
            &globals[g].storage,
            GlobalStorage::CodeSource {
                legacy_entry: None,
                ..
            }
        )
    }) || function.module_state_source != Some(InstanceStateSource::FunctionParameter)
        || function.module_state.is_none()
        || function.dynamic_origin.is_none()
        || function.signature_global.is_none()
        || function.core != FunctionCore::Ordinary
        || function.is_comprehension
        || !caps.owned_closure_reflection
        || caps.package_globals
        || caps.entry_namespace
        || caps.provider_namespace
        || definition.forward_code != 0
        || definition.introspection_kind.is_some()
        || definition.closure_names.is_some()
    {
        errors.push(format!(
            "函数 `{}` 的实例公开cell缺少真实普通实例定义",
            function.name
        ));
    }
    let unique: FxHashSet<_> = names.iter().collect();
    if unique.len() != names.len()
        || names.iter().any(String::is_empty)
        || function.env.is_some() == names.is_empty()
    {
        errors.push(format!(
            "函数 `{}` 的实例公开cell布局与真实Env不一致",
            function.name
        ));
    }
    // 与已有内部Env顺序对应；空闲转发cell保留HIR全表而非只从实际读取推断。
    if let Some(env) = function.env {
        for (_, block) in function.body.blocks.iter() {
            for statement in &block.stmts {
                if let Statement::Assign { value, .. } | Statement::Eval(value) = statement
                    && let Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::CellGetFree),
                        args,
                    } = value
                    && matches!(args.first(), Some(Operand::Local(actual)) if *actual == env)
                {
                    let matched = matches!(args.as_slice(),
                        [_, Operand::Const(Constant::I64(index)), Operand::Const(Constant::Str(name))]
                            if usize::try_from(*index).ok().and_then(|i| names.get(i)) == Some(name));
                    if !matched {
                        errors.push(format!(
                            "函数 `{}` 的实例公开cell下标不匹配原始自由变量",
                            function.name
                        ));
                    }
                }
            }
        }
    }
}

fn validate_factories(
    functions: &Arena<Function>,
    globals: &Arena<GlobalDecl>,
    errors: &mut Vec<String>,
) {
    for (caller_id, caller) in functions.iter() {
        for (_, block) in caller.body.blocks.iter() {
            for statement in &block.stmts {
                if let Statement::Assign { value, .. } | Statement::Eval(value) = statement
                    && let Rvalue::MakeFunction {
                        func,
                        instance_context,
                        env,
                        ..
                    } = value
                    && let Some((_, target)) = functions.iter().find(|(id, _)| id == func)
                    && let Some(names) = names(target)
                    && (instance_context.is_none()
                        || env.len() != names.len()
                        || source_provenance::for_function(globals, caller_id)
                            != source_provenance::for_function(globals, *func))
                {
                    errors.push(format!(
                        "函数 `{}` 的实例公开cell工厂缺少同源真实Env",
                        target.name
                    ));
                }
            }
        }
    }
}
pub(crate) fn validate_program(program: &Program, errors: &mut Vec<String>) {
    if !program.functions.iter().any(|(_, f)| names(f).is_some()) {
        return;
    }
    if !program.classes.is_empty() {
        errors.push("普通实例公开cell不得借用类域".into());
    }
    for (id, function) in program.functions.iter().filter(|(_, f)| names(f).is_some()) {
        validate_definition(id, function, &program.globals, errors);
        if source_provenance::for_function(&program.globals, id)
            != source_provenance::for_function(&program.globals, program.entry)
        {
            errors.push("实例公开cell定义不属于当前源码入口".into());
        }
    }
    validate_factories(&program.functions, &program.globals, errors);
}
pub(crate) fn validate_linked(program: &LinkedProgram, errors: &mut Vec<String>) {
    if !program.functions.iter().any(|(_, f)| names(f).is_some()) {
        return;
    }
    for (id, function) in program.functions.iter().filter(|(_, f)| names(f).is_some()) {
        validate_definition(id, function, &program.globals, errors);
        let source = source_provenance::for_function(&program.globals, id);
        let module = source.and_then(|g| match &program.globals[g].storage {
            GlobalStorage::CodeSource {
                entry,
                legacy_entry: None,
                ..
            } => program
                .modules
                .iter()
                .find(|(_, m)| m.init == *entry)
                .map(|(_, m)| m),
            _ => None,
        });
        if program.external_provider.is_some()
            || module.is_none_or(|m| {
                m.execution != ModuleExecutionKind::InstanceGlobals
                    || m.is_package
                    || m.name == "__main__"
                    || m.name.contains('.')
                    || !m.instance_capabilities.owned_closure_reflection
                    || m.instance_capabilities.provider_namespace
                    || m.instance_capabilities.entry_namespace
                    || m.instance_capabilities.package_globals
            })
        {
            errors.push("实例公开cell缺少真实注册普通源码".into());
        }
    }
    validate_factories(&program.functions, &program.globals, errors);
}
