//! 逐真实链接站点与实际context核对，不把新运行时函数或模块名字本身当资格。
use crate::*;
use std::collections::{BTreeMap, BTreeSet};

pub(super) fn validate(p: &LinkedProgram) -> bool {
    let mut actual = BTreeMap::<FnId, Vec<(i64, i64, i64, String, String)>>::new();
    let mut owners = BTreeMap::new();
    let modules: Vec<_> = p.modules.iter().collect();
    if !p.receiver_star_sites.is_empty() {
        if p.external_provider.is_some()
            || !p.candidate_modules.is_empty()
            || p.optional_sources.is_some()
            || p.source_fn_ranges.len() != modules.len()
        {
            return false;
        }
        for ((id, _), range) in modules.iter().zip(&p.source_fn_ranges) {
            for n in range.clone() {
                if owners.insert(n, *id).is_some() {
                    return false;
                }
            }
        }
        if owners.len() != p.functions.len()
            || !p
                .modules
                .iter()
                .any(|(id, m)| id == p.entry && m.execution == ModuleExecutionKind::LegacySingleton)
        {
            return false;
        }
    }
    for (id, func) in p.functions.iter() {
        for (_, block) in func.body.blocks.iter() {
            for stmt in &block.stmts {
                let value = match stmt {
                    Statement::Eval(v) | Statement::Assign { value: v, .. } => v,
                    _ => continue,
                };
                if let Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::InstanceImportReceiverStar),
                    args,
                } = value
                {
                    let [
                        Operand::Local(state),
                        Operand::Const(Constant::Str(o)),
                        Operand::Const(Constant::I64(ord)),
                        Operand::Const(Constant::I64(start)),
                        Operand::Const(Constant::I64(end)),
                        Operand::Const(Constant::Str(s)),
                    ] = args.as_slice()
                    else {
                        return false;
                    };
                    if !matches!(stmt, Statement::Eval(_)) || Some(*state) != func.module_state {
                        return false;
                    }
                    actual
                        .entry(id)
                        .or_default()
                        .push((*ord, *start, *end, o.clone(), s.clone()));
                }
                if !p.receiver_star_sites.is_empty() {
                    // 此首切所有正常跨文件值只能经真实runtime import/attr，不允静态跨文件函数或构造捕获。
                    let target = match value {
                        Rvalue::Call {
                            callee: Callee::Fn(f),
                            ..
                        }
                        | Rvalue::MakeFunction { func: f, .. } => Some(*f),
                        _ => None,
                    };
                    if target.is_some_and(|f| {
                        !owners
                            .get(&(id.into_raw().into_u32() as usize))
                            .zip(owners.get(&(f.into_raw().into_u32() as usize)))
                            .is_some_and(|(a, b)| a == b)
                    }) {
                        return false;
                    }
                }
            }
        }
    }
    let mut expected = BTreeMap::<FnId, Vec<(i64, i64, i64, String, String)>>::new();
    let mut receiving = BTreeSet::new();
    let mut publishers = BTreeSet::new();
    let module_by_id: BTreeMap<_, _> = modules.iter().map(|(id, m)| (*id, *m)).collect();
    for site in &p.receiver_star_sites {
        let Some((owner, source)) = module_by_id
            .get(&site.owner)
            .zip(module_by_id.get(&site.source))
        else {
            return false;
        };
        let kind = |m: &ModuleDef| match m.location {
            ModuleLocation::SourceAbsolute(_) => 1,
            ModuleLocation::ExecutableRelative(_) => 2,
            _ => 0,
        };
        let valid = |m: &ModuleDef| {
            !m.is_package
                && m.package.is_empty()
                && !m.name.contains('.')
                && m.name != "__main__"
                && m.file_backed_by_global
                && m.execution == ModuleExecutionKind::InstanceGlobals
                && m.instance_capabilities.ordinary_name_handlers
                && m.instance_capabilities.relative_from_import
                && m.instance_capabilities.stable_star == Default::default()
                && !m.instance_capabilities.package_globals
                && !m.instance_capabilities.provider_namespace
                && !m.instance_capabilities.entry_namespace
                && !m.instance_capabilities.owned_closure_reflection
                && m.exports.is_empty()
                && m.protected_exports.is_empty()
                && kind(m) != 0
        };
        let source_role = match site.publisher {
            ReceiverPublisherKind::ExistingDirectGlobals => {
                source.environment_reason == "ordinary-direct-globals"
                    && source.instance_capabilities.direct_globals
            }
            ReceiverPublisherKind::DemandedNamespace => {
                publishers.insert(site.source);
                source.environment_reason == "ordinary-star-publisher"
                    && !source.instance_capabilities.direct_globals
            }
        };
        if site.owner == site.source
            || site.init != owner.init
            || owner.init == source.init
            || site.ordinal < 0
            || site.start < 0
            || site.end <= site.start
            || owner.environment_reason != "ordinary-receiver-star"
            || owner.instance_capabilities.direct_globals != site.receiver_direct_globals
            || !source_role
            || !valid(owner)
            || !valid(source)
            || kind(owner) != kind(source)
            || p.modules
                .iter()
                .filter(|(_, m)| m.name == owner.name)
                .count()
                != 1
            || p.modules
                .iter()
                .filter(|(_, m)| m.name == source.name)
                .count()
                != 1
            || owners.get(&(site.init.into_raw().into_u32() as usize)) != Some(&site.owner)
            || owners.get(&(source.init.into_raw().into_u32() as usize)) != Some(&site.source)
            || !receiving.insert((site.owner, site.ordinal))
        {
            return false;
        }
        let row = expected.entry(site.init).or_default();
        if site.ordinal != row.len() as i64 || row.last().is_some_and(|prior| prior.2 > site.start)
        {
            return false;
        }
        row.push((
            site.ordinal,
            site.start,
            site.end,
            owner.name.clone(),
            source.name.clone(),
        ));
    }
    // 新的 owner 角色必须由对应真实链接站点完整消费；旧reason字符串不能独立授予资格。
    if p.modules.iter().any(|(id, m)| {
        (m.environment_reason == "ordinary-star-publisher" && !publishers.contains(&id))
            || (m.environment_reason == "ordinary-receiver-star"
                && !receiving.iter().any(|(owner, _)| *owner == id))
    }) {
        return false;
    }
    // 不接受漏掉站点、额外helper、跨函数调用、排序或重复站点。
    expected == actual
}
