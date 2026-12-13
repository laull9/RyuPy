//! 只承认有序包自身的唯一正常直线初始化路径，不按 arena 存储次序猜测顺序。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, Operand, RuntimeFn,
    Rvalue, Statement, Terminator,
};
use ryupy_base::StableStarRole as Role;

pub(super) fn validate(program: &LinkedProgram) -> bool {
    let mut owner = None;
    let mut leaves = Vec::new();
    for (_, module) in program.modules.iter() {
        let caps = module.instance_capabilities;
        match caps.stable_star {
            Role::OrderedOwner(count) => {
                if owner.replace((module, count)).is_some()
                    || count < 2
                    || !caps.package_globals
                    || !caps.direct_globals
                    || !module.is_package
                    || module.name != module.package
                    || module.name.is_empty()
                    || module.name.contains(['.', ','])
                {
                    return false;
                }
            }
            Role::OrderedLeaf(index) => {
                if module.is_package || caps.package_globals || caps.direct_globals {
                    return false;
                }
                leaves.push((index, module));
            }
            _ => continue,
        }
        if module.execution != ModuleExecutionKind::InstanceGlobals
            || caps.provider_namespace
            || caps.entry_namespace
            || caps.aot_class_guards
            || !caps.relative_from_import
            || !caps.ordinary_name_handlers
            || program.candidate_modules.contains(&module.name)
            || program
                .modules
                .iter()
                .filter(|(_, m)| m.name == module.name || m.init == module.init)
                .count()
                != 1
        {
            return false;
        }
    }
    let mut calls = 0;
    for (id, f) in program.functions.iter() {
        for (_, block) in f.body.blocks.iter() {
            for stmt in &block.stmts {
                let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = stmt else {
                    continue;
                };
                if let Rvalue::Call {
                    callee: Callee::Runtime(op),
                    ..
                } = v
                {
                    match op {
                        RuntimeFn::InstanceImportOrderedStar => {
                            if owner.is_none_or(|(dst, _)| id != dst.init)
                                || !matches!(stmt, Statement::Eval(_))
                            {
                                return false;
                            }
                            calls += 1;
                        }
                        RuntimeFn::InstanceImportStableStar | RuntimeFn::InstanceImportStar
                            if owner.is_some() =>
                        {
                            return false;
                        }
                        _ => {}
                    }
                }
            }
        }
    }
    let Some((dst, count)) = owner else {
        return leaves.is_empty() && calls == 0;
    };
    if program.external_provider.is_some() || count != calls || leaves.len() != count {
        return false;
    }
    leaves.sort_by_key(|(index, _)| *index);
    let Some((_, init)) = program.functions.iter().find(|(id, _)| *id == dst.init) else {
        return false;
    };
    if init.instance_capabilities != dst.instance_capabilities
        || !matches!(
            init.module_state_source,
            Some(InstanceStateSource::ModuleEntryParameter)
        )
        || !init.body.regions.is_empty()
    {
        return false;
    }
    let mut block = init.body.entry;
    let mut visited = rustc_hash::FxHashSet::default();
    let mut next = 0;
    loop {
        if !visited.insert(block) {
            return false;
        }
        let Some((_, b)) = init.body.blocks.iter().find(|(id, _)| *id == block) else {
            return false;
        };
        for stmt in &b.stmts {
            let Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceImportOrderedStar),
                args,
            }) = stmt
            else {
                continue;
            };
            let (ordinal, src) = leaves[next];
            if ordinal != next
                || src.package != dst.name
                || !matches!(args.as_slice(),
                    [Operand::Local(state), Operand::Const(Constant::Str(owner)), Operand::Const(Constant::Str(name))]
                    if Some(*state) == init.module_state && *owner == dst.name && *name == src.name
                        && !name.contains(',')
                        && name.rsplit_once('.').is_some_and(|(p, n)| p == owner && !n.is_empty()))
            {
                return false;
            }
            next += 1;
        }
        match &b.terminator {
            Terminator::Goto(to) => block = *to,
            Terminator::Return(None) => {
                return next == count && visited.len() == init.body.blocks.len();
            }
            _ => return false,
        }
    }
}
