//! 零参super只消费当前真实Env/首位置形参；禁止伪造cell来源、隐藏参数或入口快照。
//! 元数据不能独立授权：隐式类cell必须对上S0捕获计划，own-cell必须实际由原形参初始化。
use crate::validate::{local_decl, operand_type};
use crate::validate_class_cells::assignments;
use crate::*;

pub(crate) fn validate(program: &Program, errors: &mut Vec<String>) {
    for (id, function) in program.functions.iter() {
        let capture = program
            .classes
            .iter()
            .filter_map(|(_, class)| class.class_cell.as_ref())
            .flat_map(|cell| &cell.captures)
            .find(|capture| capture.function == id);
        for (block_id, block) in function.body.blocks.iter() {
            for (statement_index, statement) in block.stmts.iter().enumerate() {
                let (Statement::Assign {
                    value: Rvalue::InstanceZeroCall { callee, frame },
                    ..
                }
                | Statement::Eval(Rvalue::InstanceZeroCall { callee, frame })) = statement
                else {
                    continue;
                };
                if let Statement::Assign { dest, .. } = statement
                    && !local_decl(&function.body.locals, *dest)
                        .is_some_and(|decl| decl.ty == MirType::Dynamic && !decl.is_cell)
                {
                    errors.push("零参frame调用结果必须写入普通dyn槽".into());
                }
                if matches!(
                    function.module_state_source,
                    Some(InstanceStateSource::GeneratorFrame { .. })
                ) {
                    if !cfg!(feature = "native-coroutines")
                        || !valid_resume(
                            program,
                            function,
                            capture,
                            *frame,
                            block_id,
                            statement_index,
                        )
                        || operand_type(program, function, callee) != Some(MirType::Dynamic)
                        || matches!(callee, Operand::Local(local) if local_decl(&function.body.locals, *local).is_some_and(|decl| decl.is_cell))
                    {
                        errors.push("零参frame必须恢复同一协程工厂的类cell与当前首位置形参".into());
                    }
                    continue;
                }
                // 薄体同样有真实首位置参数；中性零参helper只借这些槽，不能借用lease或类Env。
                let thin = function.module_state_source
                    == Some(InstanceStateSource::StockThinLease)
                    && function.core == FunctionCore::StockThinStatic
                    && function.env.is_none()
                    && frame.class == SuperClassSource::Missing;
                // 旧静态域只为真实定义捕获 + 当前实际内建名读取签发，不准动态值泛化。
                let legacy = cfg!(feature = "native-legacy-lexical-super")
                    && function.module_state_source.is_none()
                    && matches!(frame.class, SuperClassSource::Lexical { .. })
                    && program.classes.iter().any(|(_, c)| {
                        c.class_cell.as_ref().is_some_and(|cell| {
                            cell.legacy_globals.is_some()
                                && cell.captures.iter().any(|p| p.function == id)
                        })
                    })
                    && matches!(callee,Operand::Local(v) if crate::validate_instance_module::context_dominates(function,*v,block_id,statement_index) && matches!(assignments(function,*v).as_slice(),
                        [(_,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::LoadDefaultBuiltin),args})]
                            if matches!(args.as_slice(),[Operand::Const(Constant::Str(n))] if n=="super")));
                if (!thin
                    && !legacy
                    && function.module_state_source != Some(InstanceStateSource::FunctionParameter))
                    || function.definition.is_none()
                    || operand_type(program, function, callee) != Some(MirType::Dynamic)
                    || matches!(callee, Operand::Local(local) if local_decl(&function.body.locals, *local).is_some_and(|decl| decl.is_cell))
                {
                    errors.push("零参frame调用只能属于真实实例普通函数并接收dyn目标".into());
                }
                let expected = function
                    .param_meta
                    .iter()
                    .position(|parameter| {
                        matches!(
                            parameter.kind,
                            ParamKind::PositionalOnly | ParamKind::PositionalOrKeyword
                        )
                    })
                    .and_then(|index| function.params.get(index))
                    .copied();
                if frame.first_parameter != expected {
                    errors.push(
                        "零参frame首参必须是当前函数真实首位置形参，不能是快照或隐藏参数".into(),
                    );
                }
                if let Some(parameter) = frame.first_parameter {
                    match local_decl(&function.body.locals, parameter) {
                        Some(local) if local.ty == MirType::Dynamic => {
                            if local.is_cell
                                && !valid_parameter_cell(
                                    function,
                                    parameter,
                                    block_id,
                                    statement_index,
                                )
                            {
                                errors.push(
                                    "零参frame首参cell必须由本次原形参唯一初始化并保留当前绑定"
                                        .into(),
                                );
                            }
                        }
                        _ => errors.push("零参frame首参必须是有效dyn绑定槽".into()),
                    }
                }
                let valid = match (frame.class, capture) {
                    (SuperClassSource::Lexical { environment, index }, Some(capture)) => {
                        matches!(capture.source, ClassCellEnvSource::Parameter)
                            && function.env == Some(environment)
                            && capture.index == index
                            && assignments(function, environment).is_empty()
                    }
                    (SuperClassSource::Missing, None) => true,
                    (SuperClassSource::UnsupportedFree, None) => function.env.is_some(),
                    _ => false,
                };
                if !valid {
                    errors.push(
                        "零参frame类cell必须是当前函数S0登记的真实Env槽，不能补造或换源".into(),
                    );
                }
            }
        }
    }
}

fn valid_parameter_cell(
    function: &Function,
    parameter: LocalId,
    usage_block: BlockId,
    usage_index: usize,
) -> bool {
    let writes = assignments(function, parameter);
    let [
        (
            (block, index),
            Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::CellNew),
                args,
            },
        ),
    ] = writes.as_slice()
    else {
        return false;
    };
    if *block != function.body.entry
        || !args.is_empty()
        || (usage_block == *block && usage_index <= index + 1)
    {
        return false;
    }
    let statements = &function.body.blocks[*block].stmts;
    let Some(Statement::Assign {
        dest: saved,
        value: Rvalue::Use(Operand::Local(source)),
    }) = index.checked_sub(1).and_then(|index| statements.get(index))
    else {
        return false;
    };
    *source == parameter
        && *saved != parameter
        && matches!(statements.get(index + 1), Some(Statement::Eval(Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::CellSet), args
        })) if matches!(args.as_slice(), [Operand::Local(target), Operand::Local(value)] if *target == parameter && *value == *saved))
}

// 原始 Locals 的编号跨拆分保留；首参必须来自工厂的位置形参，不能把首个隐藏
// 参数或某次入口快照当成当前绑定。ClassCell 与 Instance validators 另验 Env 和状态。
fn valid_resume(
    program: &Program,
    f: &Function,
    capture: Option<&ClassCellCapture>,
    call: ZeroCallFrame,
    block: BlockId,
    pos: usize,
) -> bool {
    let Some(c) = capture else { return false };
    let ClassCellEnvSource::GeneratorFrame {
        factory,
        environment,
        frame,
        ..
    } = c.source
    else {
        return false;
    };
    let Some((_, origin)) = program.functions.iter().find(|(id, _)| *id == factory) else {
        return false;
    };
    let Some(arg) = call.first_parameter else {
        return false;
    };
    if call.class
        != (SuperClassSource::Lexical {
            environment,
            index: c.index,
        })
        || !crate::validate_class_cells::environment_available(f, c, (block, pos))
        || !matches!(f.module_state_source,Some(InstanceStateSource::GeneratorFrame{frame:x,..}) if x==frame)
        || f.definition.is_some()
        || origin.definition.is_none()
        || origin.module_state_source != Some(InstanceStateSource::FunctionParameter)
        || origin.params.first() != Some(&arg)
        || !origin.param_meta.first().is_some_and(|p| {
            matches!(
                p.kind,
                ParamKind::PositionalOnly | ParamKind::PositionalOrKeyword
            )
        })
        || origin.env == Some(arg)
        || origin.module_state == Some(arg)
        || ![origin, f].iter().all(|fun| {
            local_decl(&fun.body.locals, arg)
                .is_some_and(|l| l.ty == MirType::Dynamic && !l.is_cell)
        })
    {
        return false;
    }
    let slot = arg.into_raw().into_u32() as usize + 4;
    let Some((_, entry)) = origin
        .body
        .blocks
        .iter()
        .find(|(id, _)| *id == origin.body.entry)
    else {
        return false;
    };
    let Terminator::Return(Some(Operand::Local(returned))) = &entry.terminator else {
        return false;
    };
    let Some(generator) = entry.stmts.iter().find_map(|s| match s {
        Statement::Assign {
            dest,
            value: Rvalue::MakeGenerator { resume, frame, .. },
        } if *resume == c.function
            && matches!(frame.get(slot),Some(Operand::Local(a)) if *a==arg) =>
        {
            Some(*dest)
        }
        _ => None,
    }) else {
        return false;
    };
    if !entry.stmts.iter().any(|s|matches!(s,Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CoroutineCreate),args}}
        if dest==returned && matches!(args.as_slice(),[Operand::Local(g)] if *g==generator))) {
        return false;
    }
    let Some((_, restore)) = f.body.blocks.iter().find(|(id, _)| *id == f.body.entry) else {
        return false;
    };
    if !restore.stmts.iter().enumerate().any(|(i,s)|matches!(s,Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ArrayGet),args}}
        if *dest==arg && (block!=f.body.entry || i<pos) && matches!(args.as_slice(),[Operand::Local(src),Operand::Const(Constant::I64(idx))] if *src==frame && *idx==slot as i64))) {
        return false;
    }
    f.body.blocks.iter().flat_map(|(_,b)|&b.stmts).all(|s|{
        let (Statement::Eval(v)|Statement::Assign{value:v,..})=s else{return true};
        !matches!(v,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ArraySet),args}
            if matches!(args.as_slice(),[Operand::Local(target),Operand::Const(Constant::I64(idx)),value]
            if *target==frame && *idx==slot as i64 && !matches!(value,Operand::Local(src) if *src==arg)))
    })
}
