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
    if calls != 1
        || owners.next().is_some()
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
