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
    let proof = program.ordered_parent_read.as_deref();
    // 此首切只签发硬来源闭图。候选名和延迟配置都不应在登记后补入同名别名。
    let named_first =
        proof.is_some_and(|e| e.site == ryupy_base::PublicationSite::BeforeIssuerStar);
    if named_first && (!program.candidate_modules.is_empty() || program.optional_sources.is_some())
    {
        return false;
    }
    let mut writes = 0;
    let mut reads = 0;
    let mut calls = 0;
    for (id, f) in program.functions.iter() {
        for (_, block) in f.body.blocks.iter() {
            for stmt in &block.stmts {
                let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = stmt else {
                    continue;
                };
                if let Rvalue::Call {
                    callee: Callee::Runtime(op),
                    args,
                } = v
                {
                    match op {
                        RuntimeFn::InstancePublishOrderedName
                        | RuntimeFn::InstanceReadOrderedParent => {
                            let Some(edge) = proof else {
                                return false;
                            };
                            let (from, to) = if matches!(op, RuntimeFn::InstancePublishOrderedName)
                            {
                                writes += 1;
                                (edge.issuer, edge.owner)
                            } else {
                                reads += 1;
                                (edge.owner, edge.reader)
                            };
                            let Some((_, src)) =
                                program.modules.iter().find(|(mid, _)| *mid == from)
                            else {
                                return false;
                            };
                            let Some((_, dst)) = program.modules.iter().find(|(mid, _)| *mid == to)
                            else {
                                return false;
                            };
                            if id != dst.init
                                || !matches!(stmt, Statement::Eval(_))
                                || !matches!(
                                    f.module_state_source,
                                    Some(InstanceStateSource::ModuleEntryParameter)
                                )
                                || !matches!(args.as_slice(), [Operand::Local(state), Operand::Const(Constant::Str(name)), Operand::Const(Constant::Str(key))]
                                    if Some(*state) == f.module_state && *name == src.name && *key == edge.key)
                            {
                                return false;
                            }
                        }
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
        return leaves.is_empty() && calls == 0 && proof.is_none();
    };
    if program.external_provider.is_some() || count != calls || leaves.len() != count {
        return false;
    }
    leaves.sort_by_key(|(index, _)| *index);
    if let Some(edge) = proof {
        let is = |id, expected: &crate::ModuleDef| {
            program
                .modules
                .iter()
                .any(|(mid, m)| mid == id && std::ptr::eq(m, expected))
        };
        let reader = leaves[count - 1].1;
        if writes != 1
            || reads != 1
            || !is(edge.owner, dst)
            || !is(edge.reader, reader)
            || !is(edge.issuer, leaves[count - 2].1)
            || (edge.site == ryupy_base::PublicationSite::BeforeIssuerStar
                && program
                    .modules
                    .iter()
                    .any(|(_, m)| m.name == format!("{}.{}", leaves[count - 2].1.name, edge.key)))
            || !ryupy_base::ordered_private_member(&edge.key)
            || program
                .modules
                .iter()
                .any(|(_, m)| m.name == format!("{}.{}", dst.name, edge.key))
            || !reader_path(program, reader.init)
        {
            return false;
        }
    }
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
    let mut published = false;
    loop {
        if !visited.insert(block) {
            return false;
        }
        let Some((_, b)) = init.body.blocks.iter().find(|(id, _)| *id == block) else {
            return false;
        };
        for stmt in &b.stmts {
            if matches!(
                stmt,
                Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::InstancePublishOrderedName),
                    ..
                })
            ) {
                let Some(edge) = proof else {
                    return false;
                };
                let expected = match edge.site {
                    ryupy_base::PublicationSite::BeforeIssuerStar => count - 2,
                    ryupy_base::PublicationSite::AfterIssuerStar => count - 1,
                };
                if published || next != expected {
                    return false;
                }
                published = true;
                continue;
            }
            let Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceImportOrderedStar),
                args,
            }) = stmt
            else {
                // source_provenance 另行验证唯一来源和压帧参数。除这对入口指令及行号，
                // 从进入父包至最后一个星号，不接受额外预写、调度或回调。
                if named_first && next < count && !matches!(stmt, Statement::Line(_)) {
                    let frame = block == init.body.entry
                        && next == 0
                        && !published
                        && matches!(
                            stmt,
                            Statement::Assign {
                                value: Rvalue::Call {
                                    callee: Callee::Runtime(
                                        RuntimeFn::ModuleExecutionSourceWithCode
                                            | RuntimeFn::TracePushWithOrigin
                                    ),
                                    ..
                                },
                                ..
                            }
                        );
                    if !frame {
                        return false;
                    }
                }
                continue;
            };
            let (ordinal, src) = leaves[next];
            if (next == count - 1 && proof.is_some() != published)
                || ordinal != next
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

// 读者也只能沿唯一正常路径执行其首次导入。禁止分支绕过、循环与不可达伪站点。
fn reader_path(program: &LinkedProgram, reader: crate::FnId) -> bool {
    let Some((_, init)) = program.functions.iter().find(|(id, _)| *id == reader) else {
        return false;
    };
    if !init.body.regions.is_empty() {
        return false;
    }
    let mut block = init.body.entry;
    let mut seen = rustc_hash::FxHashSet::default();
    let mut read = false;
    loop {
        if !seen.insert(block) {
            return false;
        }
        let Some((_, b)) = init.body.blocks.iter().find(|(id, _)| *id == block) else {
            return false;
        };
        for stmt in &b.stmts {
            if let Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(op),
                ..
            }) = stmt
            {
                match op {
                    RuntimeFn::InstanceReadOrderedParent => read = true,
                    RuntimeFn::InstanceStoreName if !read => return false,
                    _ => {}
                }
            }
        }
        match &b.terminator {
            Terminator::Goto(to) => block = *to,
            Terminator::Return(None) => return read && seen.len() == init.body.blocks.len(),
            _ => return false,
        }
    }
}
