//! 普通直属根类的词法cell必须来自实际模块槽、原类构造和唯一成功发布。
//! 不复用局部类factory/实例模块权限；用户可正常重绑公开槽而原方法仍保留原cell。
use crate::validate_class_cells::assignments;
use crate::*;
use la_arena::Arena;

pub(crate) fn valid_source(function: &Function, cell: &ClassCellDefinition, name: &str) -> bool {
    matches!(
        (assignments(function, cell.original_class).as_slice(), assignments(function, cell.cell).as_slice()),
        ([((class_block, class_index), Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::MakeClass), args
        })], [((cell_block, cell_index), _)])
        if *class_block == cell.block && class_block == cell_block && class_index + 1 == *cell_index
            && matches!(args.as_slice(), [Operand::Const(Constant::Str(value)), Operand::Array(bases), Operand::Const(Constant::Null)]
                if value == name && bases.is_empty())
    )
}

pub(crate) fn is_internal_store(statement: &Statement, cell: &ClassCellDefinition) -> bool {
    cell.ordinary.is_some_and(
        |plan| matches!(statement, Statement::SetGlobal { dest, .. } if *dest == plan.internal),
    )
}

pub(crate) fn is_public_store(statement: &Statement, cell: &ClassCellDefinition) -> bool {
    cell.ordinary.is_some_and(
        |plan| matches!(statement, Statement::SetGlobal { dest, .. } if *dest == plan.public),
    )
}

pub(crate) fn is_publication(statement: &Statement, cell: &ClassCellDefinition) -> bool {
    cell.ordinary.is_some_and(|plan| {
        matches!(statement,
        Statement::SetGlobal { dest, value: Operand::Local(value) }
        if *dest == plan.public && *value == cell.published_class)
    })
}

pub(crate) fn exclusive_internal(
    functions: &Arena<Function>,
    cell: &ClassCellDefinition,
) -> bool {
    functions.iter().all(|(id, f)| {
        id == cell.owner
            || f.body
                .blocks
                .iter()
                .all(|(_, b)| b.stmts.iter().all(|s| !is_internal_store(s, cell)))
    })
}

fn ordinary_function(function: &Function) -> bool {
    function.core == FunctionCore::Ordinary
        && function.module_state.is_none()
        && function.module_state_source.is_none()
        && function
            .body
            .blocks
            .iter()
            .all(|(_, b)| !matches!(b.terminator, Terminator::Suspend { .. }))
}

fn ordinary_global(globals: &Arena<GlobalDecl>, id: GlobalId) -> bool {
    globals.iter().any(|(key, g)| {
        key == id && g.storage == GlobalStorage::LegacyStatic && g.ty == MirType::Dynamic
    })
}

pub(crate) fn valid_origin(
    globals: &Arena<GlobalDecl>,
    entry: FnId,
    class: &ClassDef,
    owner: &Function,
    cell: &ClassCellDefinition,
) -> bool {
    let Some(plan) = cell.ordinary else {
        return false;
    };
    if cell.lexical.is_some()
        || cell.owner != entry
        || !ordinary_function(owner)
        || owner.env.is_some()
        || !owner.params.is_empty()
        || owner.definition.is_some()
        || class.is_exception
        || class.is_dataclass
        || class.is_generator_state
        || class.is_value_type
        || class.base.is_some()
        || class.builtin_base.is_some()
        || class.factory_global.is_some()
        || !ordinary_global(globals, plan.internal)
        || !ordinary_global(globals, plan.public)
        || cell
            .captures
            .iter()
            .any(|c| c.source != ClassCellEnvSource::Parameter)
        || !globals.iter().any(|(_, g)| {
            matches!(&g.storage,
            GlobalStorage::CodeSource { entry, legacy_entry: Some(_), .. } if *entry == cell.owner)
        })
        || (plan.internal == plan.public && cell.published_class != cell.original_class)
    {
        return false;
    }
    // 内部槽不能提前泄漏原类，且真实填充之后只写一次。公开槽可有用户重绑。
    let stores: Vec<_> = owner
        .body
        .blocks
        .iter()
        .flat_map(|(block, body)| {
            body.stmts
                .iter()
                .enumerate()
                .filter_map(move |(index, statement)| {
                    is_internal_store(statement, cell).then_some((block, body, index, statement))
                })
        })
        .collect();
    matches!(stores.as_slice(), [(block, body, index, Statement::SetGlobal { value: Operand::Local(original), .. })]
        if *block == cell.completion && *original == cell.original_class
            && matches!(index.checked_sub(1).and_then(|i| body.stmts.get(i)),
                Some(Statement::Eval(Rvalue::Call { callee: Callee::Runtime(RuntimeFn::CellSet), args }))
                if matches!(args.as_slice(), [Operand::Local(raw), Operand::Local(value)] if *raw == cell.cell && *value == cell.original_class)))
}

pub(crate) fn valid_environment(
    globals: &Arena<GlobalDecl>,
    cell: &ClassCellDefinition,
    target: &Function,
    id: FnId,
) -> bool {
    ordinary_function(target)
        && target.definition.is_some()
        && target.env.is_some_and(|env| {
            target.params.iter().filter(|p| **p == env).count() == 1
                && assignments(target, env).is_empty()
        })
        && crate::source_provenance::for_function(globals, cell.owner)
            .is_some_and(|owner| crate::source_provenance::for_function(globals, id) == Some(owner))
}

/// 链接后重新核实际模块入口、真实代码来源和公开导出对象；不能用模块/类的同名替代槽ID。
pub(crate) fn validate_linked(program: &LinkedProgram, errors: &mut Vec<String>) {
    let mut slots = rustc_hash::FxHashSet::default();
    for (_, class) in program.classes.iter() {
        let Some(cell) = &class.class_cell else {
            continue;
        };
        let Some(plan) = cell.ordinary else {
            continue;
        };
        let owner = program
            .functions
            .iter()
            .find_map(|(id, f)| (id == cell.owner).then_some(f));
        let modules: Vec<_> = program
            .modules
            .iter()
            .filter(|(_, m)| m.init == cell.owner)
            .collect();
        let valid = slots.insert(plan.internal)
            && exclusive_internal(&program.functions, cell)
            && owner.is_some_and(|f| {
                valid_origin(&program.globals, cell.owner, class, f, cell)
                    && valid_source(f, cell, &class.name)
            })
            && matches!(modules.as_slice(), [(_, m)]
                if m.execution == ModuleExecutionKind::LegacySingleton
                    && m.exports.iter().any(|e| e.name == class.name && e.value == plan.public))
            && cell.captures.iter().all(|capture| {
                program.functions.iter().any(|(id, f)| {
                    id == capture.function && valid_environment(&program.globals, cell, f, id)
                })
            });
        if !valid {
            errors.push("普通模块类 cell 的链接入口/真实槽/Env 来源不一致".into());
        } else if let Some(owner) = owner {
            crate::validate_class_cells::validate_definition(owner, cell, &class.name, errors);
            crate::validate_class_cells::validate_definition_flow(owner, cell, &class.name, errors);
        }
    }
}
