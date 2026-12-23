//! 按链接实体而非模块文字验证单个普通星号操作；缺少一端、伪造 operand、非入口代码一律拒绝。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, ModuleLocation,
    Operand, RuntimeFn, Rvalue, Statement,
};
use ryupy_base::StableStarRole as Role;

pub(super) fn validate(p: &LinkedProgram, calls: usize, package: bool) -> bool {
    let (owner, source, op) = if package {
        (
            Role::PackagePairOwner,
            Role::PackagePairLeaf,
            RuntimeFn::InstanceImportPackagePairStar,
        )
    } else {
        (
            Role::OrdinaryOwner,
            Role::OrdinarySource,
            RuntimeFn::InstanceImportOrdinaryStar,
        )
    };
    calls == 1 && edge(p, owner, source, op, package)
}
/// 两个具体的操作分别消耗只属于一个序号的实际模块；不能用重复的同名调用占满计数。
pub(super) fn chain(p: &LinkedProgram, calls: usize) -> bool {
    calls == 2
        && straight_chain(p)
        && !p.modules.iter().any(|(_, m)| {
            matches!(
                m.instance_capabilities.stable_star,
                Role::PackageChainLeaf(2..)
            )
        })
        && [0, 1].into_iter().all(|i| {
            edge(
                p,
                Role::PackageChainOwner,
                Role::PackageChainLeaf(i),
                RuntimeFn::InstanceImportPackagePairStar,
                true,
            )
        })
}
/// 按 CFG 正常边逐句核对；不按 BlockId/模块登记顺序假定哪一个先执行。
fn straight_chain(p: &LinkedProgram) -> bool {
    let pick = |role| {
        p.modules
            .iter()
            .find_map(|(_, m)| (m.instance_capabilities.stable_star == role).then_some(m))
    };
    let (Some(owner), Some(a), Some(b)) = (
        pick(Role::PackageChainOwner),
        pick(Role::PackageChainLeaf(0)),
        pick(Role::PackageChainLeaf(1)),
    ) else {
        return false;
    };
    let Some((_, init)) = p.functions.iter().find(|(id, _)| *id == owner.init) else {
        return false;
    };
    if !init.body.regions.is_empty() || a.init == b.init {
        return false;
    }
    let wanted = [&a.name, &b.name];
    let mut next = 0;
    let mut visited = rustc_hash::FxHashSet::default();
    let mut block = init.body.entry;
    loop {
        let Some((_, bb)) = init.body.blocks.iter().find(|(id, _)| *id == block) else {
            return false;
        };
        if !visited.insert(block) {
            return false;
        }
        for stmt in &bb.stmts {
            if let Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceImportPackagePairStar),
                args,
            }) = stmt
            {
                if !matches!(args.get(2),Some(Operand::Const(Constant::Str(name))) if wanted.get(next)==Some(&name))
                {
                    return false;
                }
                next += 1;
            }
        }
        match bb.terminator {
            crate::Terminator::Goto(to) => block = to,
            crate::Terminator::Return(None) => {
                return next == 2 && visited.len() == init.body.blocks.len();
            }
            _ => return false,
        }
    }
}
fn edge(p: &LinkedProgram, owner: Role, source: Role, op: RuntimeFn, package: bool) -> bool {
    let mut owners = p
        .modules
        .iter()
        .filter(|(_, m)| m.instance_capabilities.stable_star == owner);
    let mut sources = p
        .modules
        .iter()
        .filter(|(_, m)| m.instance_capabilities.stable_star == source);
    let (Some((dst_id, dst)), Some((src_id, src))) = (owners.next(), sources.next()) else {
        return false;
    };
    if owners.next().is_some()
        || sources.next().is_some()
        || p.external_provider.is_some()
        || dst_id == src_id
        || dst.name == src.name
        || dst.init == src.init
        || [dst_id, src_id].contains(&p.entry)
        || (package
            && (!dst.is_package
                || src.is_package
                || !dst.instance_capabilities.direct_globals
                || !dst.instance_capabilities.package_globals
                || src.instance_capabilities.package_globals
                || src.instance_capabilities.direct_globals
                || dst.name.contains('.')
                || dst.name != dst.package
                || src.package != dst.name
                || !src
                    .name
                    .rsplit_once('.')
                    .is_some_and(|(p, n)| p == dst.name && !n.is_empty())))
        || [dst, src].iter().any(|m| {
            let c = m.instance_capabilities;
            m.execution != ModuleExecutionKind::InstanceGlobals
                || m.name.is_empty()
                || (!package
                    && (m.name.contains('.')
                        || !m.package.is_empty()
                        || m.is_package
                        || c.package_globals
                        || c.direct_globals))
                || m.name == "__main__"
                || !m.file_backed_by_global
                || c.provider_namespace
                || c.entry_namespace
                || !c.ordinary_name_handlers
                || !c.relative_from_import
                || !matches!(
                    m.location,
                    ModuleLocation::SourceAbsolute(_) | ModuleLocation::ExecutableRelative(_)
                )
                || p.candidate_modules.contains(&m.name)
                || p.modules
                    .iter()
                    .filter(|(_, other)| other.name == m.name)
                    .count()
                    != 1
        })
    {
        return false;
    }
    let Some(f) = p
        .functions
        .iter()
        .find_map(|(id, f)| (id == dst.init).then_some(f))
    else {
        return false;
    };
    f.module_state_source==Some(InstanceStateSource::ModuleEntryParameter) && f.instance_capabilities==dst.instance_capabilities
     && f.body.blocks.iter().any(|(_,b)| b.stmts.iter().any(|s| matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(actual),args})
       if actual==&op && matches!(args.as_slice(),[Operand::Local(ctx),Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(n))]
          if Some(*ctx)==f.module_state && o==&dst.name && n==&src.name))))
}
